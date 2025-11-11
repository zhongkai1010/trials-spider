"""CHICTR 下载任务管理模块

提供浏览器生命周期管理、任务协调等功能。

TODO 优化点：
- 优化点 #3: 数据库连接管理优化（已部分实现）
- 优化点 #4: 页面加载等待策略优化（已完成）
- 优化点 #5: 浏览器重启重试机制
- 优化点 #6: 异常信息详细化
- 优化点 #13: 缺少重试机制
- 优化点 #15: 缺少类型注解
- 优化点 #20: 资源清理不完整（已部分实现）
- 优化点 #27: 硬编码分页大小配置化（已完成）
"""

import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple, TYPE_CHECKING

from playwright.sync_api import sync_playwright

if TYPE_CHECKING:
    from playwright.sync_api import BrowserContext, Playwright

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
    initialize_database,
)
from spiders.ctr.download.core.utils import build_result
from spiders.ctr.download.core.log import (
    format_thread_start,
    format_trial_complete,
    format_batch_update_success,
    format_batch_update_fallback,
    format_update_is_download_error,
    format_database_close_error,
)
from spiders.ctr.download.page import (
    download_and_save_page,
    open_pages,
)

logger = logging.getLogger(__name__)


def create_browser_context(playwright, download_config: Dict):
    """创建浏览器和上下文

    使用 common.browser 中的统一函数创建浏览器和上下文。

    Args:
        playwright: Playwright 实例
        download_config: 下载配置字典

    Returns:
        tuple: (browser, context)
    """
    # TODO: 优化点 #15 - 缺少类型注解：添加完整的类型注解（返回类型、参数类型）
    # 使用 common.browser 中的统一函数（供所有程序公用）
    return create_browser_context_from_config(playwright, download_config)


def process_trial_batch(
    context: "BrowserContext",
    page_trials: List[Tuple[str, str]],
    base_url: str,
    download_path: Path,
    thread_db: SQLiteClient,
    thread_id: int,
    use_batch: bool = True,
    timeout_page_load: int = 10000,
    page_load_strategy: str = "networkidle",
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
        page_load_strategy: 页面加载等待策略（优化点 #4）

    Returns:
        tuple: (成功数量, 失败数量)
    """
    # 打开所有标签页（传入超时配置和页面加载策略）
    pages = open_pages(
        context,
        page_trials,
        base_url,
        timeout_page_load=timeout_page_load,
        page_load_strategy=page_load_strategy,
    )

    # 逐个处理每个页面
    success_count = 0
    error_count = 0
    success_reg_numbers = []  # 收集成功的注册号（用于批量更新）

    for registration_number, trial_id, page in pages:
        # TODO: 优化点 #13 - 缺少重试机制：对 download_and_save_page 添加重试机制，处理临时性网络错误
        success = download_and_save_page(
            page,
            registration_number,
            download_path,
            thread_db,
            thread_id,
            timeout_page_load=timeout_page_load,
            page_load_strategy=page_load_strategy,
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
                        format_update_is_download_error(
                            thread_id, registration_number, e
                        )
                    )
        else:
            error_count += 1

    # 批量更新成功的记录（优化点 #3, #26）
    if use_batch and success_reg_numbers:
        try:
            updated = batch_update_ctr_trials_is_download(
                thread_db, success_reg_numbers, is_download=1
            )
            logger.info(format_batch_update_success(thread_id, updated))
        except Exception as e:
            logger.warning(format_batch_update_fallback(thread_id, e))
            # 回退到逐条更新
            # TODO: 优化点 #6 - 异常信息详细化：记录逐条更新时的异常信息
            for reg_num in success_reg_numbers:
                try:
                    update_ctr_trials_is_download(thread_db, reg_num, 1)
                except Exception:
                    pass

    return success_count, error_count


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
            return build_result(thread_id, start_index, end_index, 0, 0, 0)

        # 步骤6: 从配置中获取下载配置，设置分页大小（每批处理的记录数）
        download_config = config.get("download", {})
        # 优化点 #27 - 硬编码分页大小配置化（已实现）：从配置文件读取分页大小
        page_size = download_config.get("page_size", 10)  # 分页大小（每批处理的记录数）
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
            # TODO: 优化点 #5 - 浏览器重启重试机制：添加浏览器错误处理和自动重启功能
            # TODO: 优化点 #13 - 缺少重试机制：添加重试机制处理下载失败的情况
            browser, context = create_browser_context(playwright, download_config)

            try:
                # 步骤10: 按分页循环处理数据（每批处理 page_size 条记录）
                # TODO: 优化点 #5 - 浏览器重启重试机制：在循环中添加浏览器错误检测和自动重启
                for page_start in range(0, total_count, page_size):
                    # 步骤11: 计算当前批次的结束位置（确保不超过总数据量）
                    page_end = min(page_start + page_size, total_count)
                    # 步骤12: 获取当前批次的数据切片
                    page_trials = all_trials[page_start:page_end]

                    # 步骤13: 处理一批数据（打开标签页、下载页面、保存文件、更新数据库）
                    # TODO: 优化点 #13 - 缺少重试机制：对 process_trial_batch 添加重试机制，处理临时性错误
                    # 优化点 #4 - 页面加载等待策略优化：从配置读取页面加载策略
                    page_load_strategy = download_config.get(
                        "page_load_strategy", "networkidle"
                    )
                    success_count, error_count = process_trial_batch(
                        context,
                        page_trials,
                        base_url,
                        download_path_abs,
                        thread_db,
                        thread_id,
                        use_batch=use_batch,
                        timeout_page_load=timeout_page_load_download,
                        page_load_strategy=page_load_strategy,
                    )

                    # 步骤14: 累计统计信息（累加成功数、失败数，增加处理总数）
                    total_success += success_count
                    total_error += error_count
                    total_processed += success_count + error_count

                # 步骤15: 构建并返回处理结果字典（包含线程ID、索引范围、统计数据等）
                return build_result(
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
            logger.warning(format_database_close_error(thread_id, e))
