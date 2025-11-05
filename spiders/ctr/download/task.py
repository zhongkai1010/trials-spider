"""CHICTR 页面下载任务处理模块

提供线程级别的页面下载逻辑，包括页面下载、文件保存等功能。
"""

import os
import re
import sys
from pathlib import Path
from typing import Dict

from playwright.sync_api import sync_playwright

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.browser import (
    create_browser,
    create_browser_context,
)
from common.sqlite import SQLiteClient

from spiders.ctr.store import (
    get_chictr_trials_unparsed_data,
    update_chictr_trials_is_parsed,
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
    page,
    registration_number: str,
    download_path: Path,
    thread_db: SQLiteClient,
    thread_id: int,
) -> bool:
    """下载并保存单个页面

    Args:
        page: Playwright 页面对象
        registration_number: 注册号
        download_path: 下载保存路径
        thread_db: 数据库连接
        thread_id: 线程ID

    Returns:
        bool: 是否成功
    """
    try:
        # 切换到当前标签页
        page.bring_to_front()

        # 确保页面已加载完成
        try:
            page.wait_for_load_state("networkidle", timeout=10000)
        except Exception:
            pass  # 如果已加载完成或超时，继续处理

        # 获取页面源码
        content = page.content()

        # 过滤掉 script 标签
        content = _filter_script_tags(content)

        # 创建保存文件路径
        filename = f"{registration_number}.html"
        file_path = download_path / filename

        # 保存到文件
        file_path.write_text(content, encoding="utf-8")

        # 更新数据库，标记为已解析
        update_chictr_trials_is_parsed(thread_db, registration_number, 1)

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
        except Exception:
            pass


def _open_pages(context, page_trials: list, base_url: str) -> list:
    """一次性打开所有标签页

    Args:
        context: 浏览器上下文
        page_trials: 试验数据列表，每个元素是 (registration_number, trial_id)
        base_url: 基础URL

    Returns:
        list: 页面对象列表，每个元素是 (registration_number, trial_id, page)
    """
    pages = []
    for registration_number, trial_id in page_trials:
        url = f"{base_url}?proj={trial_id}"
        page = context.new_page()
        pages.append((registration_number, trial_id, page))
        # 导航到页面（不等待加载完成，让所有页面并行加载）
        page.goto(url, wait_until="domcontentloaded")

    # 等待所有页面加载完成
    for registration_number, trial_id, page in pages:
        try:
            page.wait_for_load_state("networkidle", timeout=30000)
        except Exception:
            pass  # 如果超时，继续处理

    return pages


def _create_browser_context(playwright, download_config: Dict):
    """创建浏览器和上下文

    Args:
        playwright: Playwright 实例
        download_config: 下载配置字典

    Returns:
        tuple: (browser, context)
    """
    browser = create_browser(
        playwright,
        headless=download_config.get("headless", True),
        slow_mo=download_config.get("slow_mo", 500),
    )

    user_agent = download_config.get("user_agent")
    context = create_browser_context(
        browser,
        viewport_width=download_config.get("viewport_width", 1920),
        viewport_height=download_config.get("viewport_height", 1080),
        user_agent=user_agent if user_agent else None,
        locale=download_config.get("locale", "zh-CN"),
        timezone_id=download_config.get("timezone", "Asia/Shanghai"),
        permissions=download_config.get("permissions", ["geolocation"]),
    )

    return browser, context


def _process_trial_batch(
    context,
    page_trials: list,
    base_url: str,
    download_path: Path,
    thread_db: SQLiteClient,
    thread_id: int,
) -> tuple[int, int]:
    """处理一批试验数据

    Args:
        context: 浏览器上下文
        page_trials: 试验数据列表
        base_url: 基础URL
        download_path: 下载保存路径
        thread_db: 数据库连接
        thread_id: 线程ID

    Returns:
        tuple: (成功数量, 失败数量)
    """
    # 打开所有标签页
    pages = _open_pages(context, page_trials, base_url)

    # 逐个处理每个页面
    success_count = 0
    error_count = 0

    for registration_number, trial_id, page in pages:
        success = _download_and_save_page(
            page, registration_number, download_path, thread_db, thread_id
        )
        # 记录每条处理完成的日志
        logger.info(format_trial_complete(thread_id, registration_number, success))
        if success:
            success_count += 1
        else:
            error_count += 1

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
    thread_db = SQLiteClient(database_path)
    thread_db.conn.execute("PRAGMA busy_timeout = 30000")

    try:
        # 步骤4: 从数据库获取该索引范围内的未解析数据
        limit = end_index - start_index
        offset = start_index
        all_trials = get_chictr_trials_unparsed_data(
            thread_db, limit=limit, offset=offset
        )
        total_count = len(all_trials)

        # 步骤5: 如果没有数据，直接返回空结果
        if total_count == 0:
            return _build_result(thread_id, start_index, end_index, 0, 0, 0)

        # 步骤6: 从配置中获取下载配置，设置分页大小（每批处理的记录数）
        download_config = config.get("download", {})
        page_size = 10  # 分页大小（每批处理的记录数）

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
                try:
                    context.close()
                    browser.close()
                except Exception:
                    pass
    finally:
        # 步骤17: 关闭数据库连接（在整个线程处理完成后统一关闭，确保资源释放）
        try:
            thread_db.close()
        except Exception:
            pass
