"""CHICTR 页面下载任务处理模块

提供线程级别的页面下载逻辑，包括页面下载、文件保存等功能。
"""

import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, TYPE_CHECKING

from playwright.sync_api import sync_playwright

if TYPE_CHECKING:
    from playwright.sync_api import BrowserContext, Page

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.browser import (
    create_browser_context_from_config,
    cleanup_browser_resources,
)
from common.sqlite import SQLiteClient

from store import (
    get_ctr_trials_undownloaded_data,
    update_ctr_trials_is_download,
    batch_update_ctr_trials_is_download,
)
from spiders.ctr.download.utils import format_thread_start, format_trial_complete

logger = logging.getLogger(__name__)


def _filter_script_tags(content: str) -> str:
    """过滤掉 HTML 中的 script 标签

    Args:
        content: 原始 HTML 内容

    Returns:
        str: 过滤后的 HTML 内容
    """
    return re.sub(
        r"<script\b[^>]*>.*?</script>",
        "",
        content,
        flags=re.IGNORECASE | re.DOTALL,
    )


def _download_and_save_page(
    page: "Page",
    registration_number: str,
    download_path: Path,
    thread_db: SQLiteClient,
    thread_id: int,
    timeout_page_load: int = 10000,
) -> bool:
    """下载并保存单个页面

    Args:
        page: Playwright 页面对象
        registration_number: 注册号
        download_path: 下载保存路径
        thread_db: 数据库连接
        thread_id: 线程ID
        timeout_page_load: 页面加载超时时间（毫秒，优化点 #1）

    Returns:
        bool: 是否成功
    """
    try:
        # 切换到当前标签页
        page.bring_to_front()

        # 确保页面已加载完成（使用配置的超时时间，优化点 #1, #4）
        try:
            page.wait_for_load_state("networkidle", timeout=timeout_page_load)
        except Exception as load_state_error:
            # 优化点 #6 - 异常信息详细化：详细记录异常信息，区分可忽略异常
            from spiders.ctr.scraper.utils import (
                is_ignorable_exception,
                log_exception_details,
            )

            # 判断是否可忽略（超时异常在页面加载场景下通常可忽略，因为页面可能已经加载完成）
            if is_ignorable_exception(load_state_error):
                # 可忽略异常，记录 DEBUG 级别日志
                log_exception_details(
                    load_state_error,
                    "等待页面加载完成（可忽略）",
                    thread_id,
                    logger,
                    level="debug",
                    additional_info={
                        "注册号": registration_number,
                        "操作": "继续处理",
                        "说明": "页面可能已加载完成，继续处理",
                    },
                )
            else:
                # 需处理异常，记录 WARNING 级别日志
                log_exception_details(
                    load_state_error,
                    "等待页面加载完成",
                    thread_id,
                    logger,
                    level="warning",
                    additional_info={
                        "注册号": registration_number,
                        "操作": "继续处理",
                        "说明": "页面加载状态等待异常，但继续处理",
                    },
                )
            # 如果已加载完成或超时，继续处理
            pass

        # 获取页面源码
        content = page.content()

        # 过滤掉 script 标签
        content = _filter_script_tags(content)

        # 优化点 #19 - 输入验证不足：验证文件名和路径安全性
        from common.file import (
            validate_filename,
            sanitize_filename,
            validate_path_safety,
        )

        # 验证注册号作为文件名
        valid, error = validate_filename(registration_number)
        if not valid:
            # 清理文件名
            safe_filename = sanitize_filename(registration_number)
            logger.warning(
                f"线程 {thread_id} 注册号包含不安全字符，已清理: "
                f"{registration_number} -> {safe_filename}"
            )
            registration_number = safe_filename

        filename = f"{registration_number}.html"
        file_path = download_path / filename

        # 验证最终文件路径安全性
        valid, error = validate_path_safety(file_path, download_path)
        if not valid:
            raise ValueError(f"文件路径不安全: {error}")

        # 保存到文件
        file_path.write_text(content, encoding="utf-8")

        # 注意：数据库更新已移至 _process_trial_batch 中进行批量更新（优化点 #3, #26）
        # 这里不再立即更新，而是由调用方收集成功后批量更新

        return True

    except Exception as e:
        logger.error(
            f"线程 {thread_id} 下载失败：注册号={registration_number}, 错误={e}"
        )
        return False
    finally:
        # 关闭当前标签页
        try:
            page.close()
        except Exception as close_error:
            # 优化点 #6 - 异常信息详细化：记录关闭页面时的异常
            from spiders.ctr.scraper.utils import log_exception_details

            log_exception_details(
                close_error,
                "关闭页面",
                thread_id,
                logger,
                level="warning",
                additional_info={
                    "注册号": registration_number,
                    "说明": "关闭页面时发生异常，但不影响主流程",
                },
            )


def _open_pages(
    context: "BrowserContext",
    page_trials: List[Tuple[str, str]],
    base_url: str,
    timeout_page_load: int = 30000,
) -> List[Tuple[str, str, "Page"]]:
    """一次性打开所有标签页

    Args:
        context: 浏览器上下文
        page_trials: 试验数据列表，每个元素是 (registration_number, trial_id)
        base_url: 基础URL
        timeout_page_load: 页面加载超时时间（毫秒，优化点 #1）

    Returns:
        list: 页面对象列表，每个元素是 (registration_number, trial_id, page)
    """
    pages = []
    # 优化点 #19 - 输入验证不足：验证 URL
    from common.browser import validate_url, build_safe_url

    # 验证 base_url
    valid, error = validate_url(base_url)
    if not valid:
        raise ValueError(f"基础 URL 验证失败: {error}")

    for registration_number, trial_id in page_trials:
        # 安全地构建 URL（防止 URL 注入）
        success, url, url_error = build_safe_url(base_url, {"proj": trial_id})
        if not success:
            raise ValueError(f"URL 构建失败: {url_error}")

        page = context.new_page()
        pages.append((registration_number, trial_id, page))
        # 导航到页面（不等待加载完成，让所有页面并行加载）
        page.goto(url, wait_until="domcontentloaded")

    # 等待所有页面加载完成（使用配置的超时时间，优化点 #1）
    for registration_number, trial_id, page in pages:
        try:
            page.wait_for_load_state("networkidle", timeout=timeout_page_load)
        except Exception:
            pass  # 如果超时，继续处理

    return pages


def _create_browser_context(playwright, download_config: Dict):
    """创建浏览器和上下文

    使用 common.browser 中的统一函数创建浏览器和上下文。

    Args:
        playwright: Playwright 实例
        download_config: 下载配置字典

    Returns:
        tuple: (browser, context)
    """
    # 使用 common.browser 中的统一函数（供所有程序公用）
    return create_browser_context_from_config(playwright, download_config)


def _process_trial_batch(
    context: "BrowserContext",
    page_trials: List[Tuple[str, str]],
    base_url: str,
    download_path: Path,
    thread_db: SQLiteClient,
    thread_id: int,
    use_batch: bool = True,
    timeout_page_load: int = 10000,
) -> tuple[int, int]:
    """处理一批试验数据（支持批量更新优化）

    Args:
        context: 浏览器上下文
        page_trials: 试验数据列表
        base_url: 基础URL
        download_path: 下载保存路径
        thread_db: 数据库连接
        thread_id: 线程ID
        use_batch: 是否使用批量更新（默认 True，优化点 #3, #26）
        timeout_page_load: 页面加载超时时间（毫秒，优化点 #1）

    Returns:
        tuple: (成功数量, 失败数量)
    """
    # 打开所有标签页（传入超时配置）
    pages = _open_pages(
        context, page_trials, base_url, timeout_page_load=timeout_page_load
    )

    # 逐个处理每个页面
    success_count = 0
    error_count = 0
    success_reg_numbers = []  # 收集成功的注册号（用于批量更新）

    for registration_number, trial_id, page in pages:
        success = _download_and_save_page(
            page, registration_number, download_path, thread_db, thread_id
        )
        # 记录每条处理完成的日志
        logger.info(format_trial_complete(thread_id, registration_number, success))
        if success:
            success_count += 1
            if use_batch:
                # 收集成功的注册号，稍后批量更新
                success_reg_numbers.append(registration_number)
            else:
                # 不使用批量更新，立即更新
                try:
                    update_ctr_trials_is_download(thread_db, registration_number, 1)
                except Exception as e:
                    logger.warning(
                        f"线程 {thread_id} 更新 is_download 失败：注册号={registration_number}, 错误={e}"
                    )
        else:
            error_count += 1

    # 批量更新成功的记录（优化点 #3, #26）
    if use_batch and success_reg_numbers:
        try:
            updated = batch_update_ctr_trials_is_download(
                thread_db, success_reg_numbers, is_download=1
            )
            logger.info(
                f"线程 {thread_id} 批量更新 {updated} 条记录的 is_download 字段"
            )
        except Exception as e:
            logger.warning(f"线程 {thread_id} 批量更新失败，回退到逐条更新: {e}")
            # 回退到逐条更新
            for reg_num in success_reg_numbers:
                try:
                    update_ctr_trials_is_download(thread_db, reg_num, 1)
                except Exception:
                    pass

    return success_count, error_count


def _build_result(
    thread_id: int,
    start_index: int,
    end_index: int,
    total_processed: int,
    success_count: int,
    error_count: int,
) -> Dict:
    """构建处理结果字典

    Args:
        thread_id: 线程ID
        start_index: 起始索引
        end_index: 结束索引
        total_processed: 总处理数
        success_count: 成功数
        error_count: 失败数

    Returns:
        dict: 处理结果
    """
    return {
        "thread_id": thread_id,
        "start_index": start_index,
        "end_index": end_index,
        "total_processed": total_processed,
        "success_count": success_count,
        "error_count": error_count,
        "status": "completed",
    }


def process_trials_range(
    start_index: int,
    end_index: int,
    thread_id: int,
    database_path: str,
    base_url: str,
    download_path: Path,
    config: Dict,
) -> Dict:
    """处理指定范围的试验数据

    每个线程创建一个浏览器实例，按分页处理数据。
    每批数据一次性打开所有标签页，逐个切换到标签下载后关闭。

    Args:
        start_index: 起始索引（从0开始）
        end_index: 结束索引（不包含）
        thread_id: 线程ID
        database_path: 数据库文件路径
        base_url: 基础URL
        download_path: 下载保存路径
        config: 配置字典

    Returns:
        dict: 处理结果
    """
    # 步骤1: 记录线程开始处理的日志
    logger.info(format_thread_start(thread_id, start_index, end_index))

    # 步骤2: 转换为绝对路径（目录已在 run.py 中创建）
    download_path_abs = Path(download_path).resolve()

    # 步骤3: 在线程中创建独立的数据库连接（整个线程生命周期内复用）
    # 注意：每个线程必须使用独立的数据库连接，这是 SQLite 多线程操作的要求
    # 优化点 #3：使用统一的数据库初始化函数，确保配置一致（WAL模式、busy_timeout等）
    from store import initialize_database

    download_config = config.get("download", {})
    use_wal_mode = download_config.get("use_wal_mode", True)
    thread_db = initialize_database(database_path, use_wal_mode)

    try:
        # 步骤4: 从数据库获取该索引范围内的未下载数据
        limit = end_index - start_index
        offset = start_index
        all_trials = get_ctr_trials_undownloaded_data(
            thread_db, limit=limit, offset=offset
        )
        total_count = len(all_trials)

        # 步骤5: 如果没有数据，直接返回空结果
        if total_count == 0:
            return _build_result(thread_id, start_index, end_index, 0, 0, 0)

        # 步骤6: 从配置中获取下载配置，设置分页大小（每批处理的记录数）
        download_config = config.get("download", {})
        page_size = 10  # 分页大小（每批处理的记录数）
        # 步骤6.1: 获取是否启用批量操作的配置（优化点 #3, #26）
        use_batch = download_config.get("db_batch_enabled", True)
        # 步骤6.2: 获取超时时间配置（优化点 #1）
        timeout_page_load = download_config.get("timeout_page_load", 10000)
        timeout_page_load_download = download_config.get(
            "timeout_page_load_download", 30000
        )

        # 步骤7: 初始化统计变量，用于记录处理过程中的成功数、失败数和处理总数
        total_processed = 0
        total_success = 0
        total_error = 0

        # 步骤8: 在线程中创建独立的 Playwright 实例和浏览器（整个线程生命周期内复用）
        # 使用 with 语句确保资源正确释放
        with sync_playwright() as playwright:
            # 步骤9: 根据配置创建浏览器和上下文（包含 viewport、user_agent 等设置）
            browser, context = _create_browser_context(playwright, download_config)

            try:
                # 步骤10: 按分页循环处理数据（每批处理 page_size 条记录）
                for page_start in range(0, total_count, page_size):
                    # 步骤11: 计算当前批次的结束位置（确保不超过总数据量）
                    page_end = min(page_start + page_size, total_count)
                    # 步骤12: 获取当前批次的数据切片
                    page_trials = all_trials[page_start:page_end]

                    # 步骤13: 处理一批数据（打开标签页、下载页面、保存文件、更新数据库）
                    success_count, error_count = _process_trial_batch(
                        context,
                        page_trials,
                        base_url,
                        download_path_abs,
                        thread_db,
                        thread_id,
                        use_batch=use_batch,
                        timeout_page_load=timeout_page_load_download,
                    )

                    # 步骤14: 累计统计信息（累加成功数、失败数，增加处理总数）
                    total_success += success_count
                    total_error += error_count
                    total_processed += success_count + error_count

                # 步骤15: 构建并返回处理结果字典（包含线程ID、索引范围、统计数据等）
                return _build_result(
                    thread_id,
                    start_index,
                    end_index,
                    total_processed,
                    total_success,
                    total_error,
                )

            finally:
                # 步骤16: 清理浏览器资源（关闭上下文和浏览器，释放系统资源）
                # 优化点 #20 - 资源清理不完整：使用统一的资源清理函数，确保所有资源都被正确清理
                # 使用 common.browser 中的统一函数（供所有程序公用）
                cleanup_browser_resources(browser, context, None, thread_id, logger)
    finally:
        # 步骤17: 关闭数据库连接（在整个线程处理完成后统一关闭，确保资源释放）
        # 优化点 #3：确保连接正确关闭，避免资源泄漏
        try:
            if thread_db:
                thread_db.close()
        except Exception as e:
            logger.warning(f"线程 {thread_id} 关闭数据库连接时出错: {e}")
