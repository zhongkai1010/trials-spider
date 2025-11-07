"""CHICTR 数据抓取页面处理模块

提供单个页面的处理逻辑，包括页面加载、表格监听、数据提取等。
"""

import os
import sys
import time
from typing import Any, Dict, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import BrowserContext, Page

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.browser import clean_text
from common.sqlite import SQLiteClient

from spiders.ctr.scraper.utils import (
    extract_row_data,
    get_table_rows,
    process_table_rows,
)
from spiders.ctr.scraper.log import (
    format_listening_start,
    format_page_invalid,
    format_table_found,
    format_page_operation_error,
    format_context_access_error,
    format_context_exception,
    format_listening_timeout,
    format_tab_switch,
)
from common.browser import (
    check_page_valid,
    check_context_valid,
    is_browser_connection_error,
)
from spiders.ctr.scraper.error import (
    handle_listening_loop_error,
    log_exception_details,
    is_ignorable_exception,
)
from spiders.ctr.scraper.sleep import SleepManager
from spiders.ctr.scraper.constants import (
    URL_PARAM_PAGE,
    TABLE_SELECTOR,
    PAGE_LOAD_STATE_DOMCONTENTLOADED,
    PAGE_LOAD_STATE_LOAD,
    PAGE_LOAD_STATE_NETWORKIDLE,
    DEFAULT_PAGE_LOAD_STRATEGY,
)
from spiders.ctr.scraper.data import save_page_data

logger = logging.getLogger(__name__)


def process_single_page(
    page: "Page",
    context: "BrowserContext",
    page_num: int,
    base_url: str,
    thread_db: SQLiteClient,
    thread_id: int,
    sleep_manager: SleepManager,
    use_batch: bool = True,
    timeout_config: Optional[Dict[str, Any]] = None,
) -> tuple[int, int]:
    """处理单个页面

    Args:
        page: Playwright 页面对象
        context: 浏览器上下文对象
        page_num: 页码
        base_url: 基础URL
        thread_db: 数据库连接
        thread_id: 线程ID
        sleep_manager: 休眠管理器，用于优化休眠时间
        use_batch: 是否使用批量操作（默认 True）
        timeout_config: 超时时间配置字典（优化点 #1）

    Returns:
        tuple: (成功数量, 失败数量)
    """
    # 设置默认超时配置（优化点 #1 - 硬编码超时时间配置化）
    if timeout_config is None:
        timeout_config = {}
    timeout_listening_table = timeout_config.get("timeout_listening_table", 300)
    timeout_table_check = timeout_config.get("timeout_table_check", 2000)
    timeout_page_load = timeout_config.get("timeout_page_load", 10000)
    timeout_table_visible = timeout_config.get("timeout_table_visible", 10000)
    timeout_row_visible = timeout_config.get("timeout_row_visible", 5000)
    timeout_cell_text = timeout_config.get("timeout_cell_text", 3000)
    timeout_element_attribute = timeout_config.get("timeout_element_attribute", 3000)
    # 页面加载等待策略（优化点 #4 - 页面加载等待策略优化）
    page_load_strategy = timeout_config.get(
        "page_load_strategy", DEFAULT_PAGE_LOAD_STRATEGY
    )
    # 加载指定页面
    # 优化点 #19 - 输入验证不足：验证 URL 和页码
    from common.browser import (
        validate_url,
        validate_page_number,
        build_safe_url,
    )

    # 验证页码
    valid, error = validate_page_number(page_num)
    if not valid:
        raise ValueError(f"页码验证失败: {error}")

    # 验证 base_url
    valid, error = validate_url(base_url)
    if not valid:
        raise ValueError(f"URL 验证失败: {error}")

    # 安全地构建 URL（防止 URL 注入）
    success, url, url_error = build_safe_url(base_url, {URL_PARAM_PAGE: page_num})
    if not success:
        raise ValueError(f"URL 构建失败: {url_error}")

    page.goto(url)
    # 优化点 #4 - 页面加载等待策略优化：使用配置的等待策略
    # 验证等待策略有效性
    valid_strategies = [
        PAGE_LOAD_STATE_DOMCONTENTLOADED,
        PAGE_LOAD_STATE_LOAD,
        PAGE_LOAD_STATE_NETWORKIDLE,
    ]
    if page_load_strategy not in valid_strategies:
        logger.warning(
            f"线程 {thread_id} 无效的页面加载策略: {page_load_strategy}，使用默认值: {DEFAULT_PAGE_LOAD_STRATEGY}"
        )
        page_load_strategy = DEFAULT_PAGE_LOAD_STRATEGY
    page.wait_for_load_state(page_load_strategy, timeout=timeout_page_load)
    sleep_manager.sleep_after_page_load()

    # 表格选择器（优化点 #9 - 魔法字符串提取为配置或常量：已提取到 constants.py）
    table_selector = TABLE_SELECTOR

    # 死循环监听表格元素，使用配置的超时时间（优化点 #1）
    start_time = time.time()
    timeout_seconds = timeout_listening_table  # 从配置读取超时时间（秒）
    table_found = False
    current_page_obj = page

    logger.info(format_listening_start(thread_id, page_num, timeout_seconds))

    # 优化点 #24 - 监听循环效率优化：减少不必要的检查，优化检查频率
    # 优化措施：
    # 1. 降低页面有效性检查频率（每5次循环检查一次）
    # 2. 使用更长的 wait_for 超时时间，减少循环次数
    # 3. 缓存 locator 对象，避免重复创建
    # 4. 根据检查结果动态调整检查间隔
    check_count = 0
    page_validity_check_interval = 5  # 每5次循环检查一次页面有效性
    last_page_check = 0  # 上次检查页面的时间戳
    min_check_interval = 0.3  # 最小检查间隔（秒），避免过于频繁

    while time.time() - start_time < timeout_seconds:
        try:
            # 优化：降低页面有效性检查频率（每N次循环检查一次）
            check_count += 1
            current_time = time.time()

            # 检查最小间隔，避免过于频繁的检查
            if current_time - last_page_check < min_check_interval:
                sleep_manager.sleep_with_backoff()
                continue

            last_page_check = current_time

            # 定期检查页面和上下文是否有效（降低检查频率）
            if check_count % page_validity_check_interval == 0:
                if not check_page_valid(current_page_obj, context):
                    logger.error(format_page_invalid(thread_id, page_num))
                    break

            # 检查当前页面的表格是否存在（优化：使用更长的超时时间，减少循环次数）
            try:
                # 缓存 locator 对象，避免重复创建（优化点 #24）
                table_element = current_page_obj.locator(table_selector)

                # 优化：使用更长的超时时间（timeout_table_check * 2），减少循环次数
                # 如果表格很快出现，会立即返回；如果不存在，会等待更长时间再继续循环
                extended_timeout = min(timeout_table_check * 2, 5000)  # 最多5秒

                try:
                    table_element.wait_for(state="visible", timeout=extended_timeout)
                    # 检查表格是否有行
                    rows_element = table_element.locator("tbody > tr")
                    rows_count = rows_element.count()

                    if rows_count > 0:
                        # 表格存在且有数据
                        table_found = True
                        logger.info(format_table_found(thread_id, page_num, rows_count))
                        # 成功找到表格，重置退避计数器
                        sleep_manager.reset_backoff()
                        break
                except Exception as table_wait_error:
                    # 优化点 #6 - 异常信息详细化：详细记录异常信息，区分可忽略异常

                    # 判断是否可忽略（超时等异常在监听场景下可忽略）
                    if is_ignorable_exception(table_wait_error):
                        # 可忽略异常，记录 DEBUG 级别日志（降低日志频率）
                        if check_count % 10 == 0:  # 每10次检查记录一次，减少日志量
                            log_exception_details(
                                table_wait_error,
                                "等待表格可见（可忽略）",
                                thread_id,
                                logger,
                                level="debug",
                                additional_info={
                                    "页面": page_num,
                                    "操作": "继续监听",
                                    "说明": "表格不存在或不可见，继续监听",
                                },
                            )
                    else:
                        # 需处理异常，记录 WARNING 级别日志
                        log_exception_details(
                            table_wait_error,
                            "等待表格可见",
                            thread_id,
                            logger,
                            level="warning",
                            additional_info={
                                "页面": page_num,
                                "操作": "继续监听",
                                "说明": "表格等待异常，但继续监听",
                            },
                        )
                    # 表格不存在或不可见，继续监听
                    pass
            except Exception as locator_error:
                # locator 操作异常，可能是页面已关闭
                if is_browser_connection_error(locator_error):
                    logger.error(
                        format_page_operation_error(thread_id, page_num, locator_error)
                    )
                    break
                # 其他异常，详细记录但继续监听（降低日志频率）
                if check_count % 5 == 0:  # 每5次检查记录一次
                    log_exception_details(
                        locator_error,
                        "定位器操作",
                        thread_id,
                        logger,
                        level="warning",
                        additional_info={
                            "页面": page_num,
                            "操作": "继续监听",
                            "说明": "定位器操作异常，但继续监听",
                        },
                    )
                pass

            # 如果当前页面没有表格，尝试切换到最后一个标签页（降低切换频率）
            if check_count % 3 == 0:  # 每3次循环检查一次标签页切换
                try:
                    if context and len(context.pages) > 1:
                        last_page = context.pages[-1]
                        if last_page != current_page_obj:
                            # 优化点 #10 - 日志格式统一：使用格式化函数
                            logger.info(format_tab_switch(thread_id))
                            current_page_obj = last_page
                            # 切换到最后一个标签页
                            current_page_obj.bring_to_front()
                            sleep_manager.sleep_after_tab_switch()
                except Exception as context_error:
                    # context 访问异常，退出循环
                    logger.error(
                        format_context_access_error(thread_id, page_num, context_error)
                    )
                    break

            # 使用指数退避策略休眠，避免CPU占用过高
            # 连续失败时会自动增加等待时间，减少无效轮询
            sleep_manager.sleep_with_backoff()

        except SystemExit:
            # 停止请求，重新抛出
            raise
        except Exception as e:
            # 使用公共函数处理监听循环异常
            should_break, should_continue = handle_listening_loop_error(
                e, thread_id, page_num, logger
            )
            if should_break:
                break
            if should_continue:
                # 错误后使用退避策略休眠，连续失败时等待时间会逐渐增加
                sleep_manager.sleep_after_error()
                continue

    # 检查是否找到表格或 context 是否正常
    if not table_found:
        # 再次检查 context 是否正常（可能在循环中 context 已经异常）
        if not check_context_valid(context):
            # context 异常，抛出异常让上层处理（会触发浏览器重新创建）
            elapsed_time = time.time() - start_time
            logger.error(format_context_exception(thread_id, page_num, elapsed_time))
            raise RuntimeError(f"浏览器上下文异常，无法继续处理页面 {page_num}")

        # 超时：抛出异常让上层处理，而不是直接退出进程
        # 优化点 #7 - 进程退出方式优化：抛出异常而非直接退出，支持错误处理
        elapsed_time = time.time() - start_time
        logger.error(format_listening_timeout(thread_id, page_num, elapsed_time))
        # 抛出超时异常，让上层处理（可以跳过当前页面，继续处理其他页面）
        raise TimeoutError(
            f"线程 {thread_id} 处理页面 {page_num} 时超时（{elapsed_time:.1f}秒），"
            f"未找到表格元素。建议：检查页面是否正常加载，或增加超时时间配置"
        )

    # 获取表格行（使用找到表格的页面对象，传递超时配置，优化点 #1）
    rows_element, rows_count = get_table_rows(
        current_page_obj, timeout_table_visible=timeout_table_visible
    )

    # 处理所有行，获取数据列表（传递超时配置，优化点 #1）
    # 创建带超时配置的 extract_row_data 包装函数
    def extract_row_data_with_timeout(cells, clean_text_func):
        return extract_row_data(
            cells,
            clean_text_func,
            timeout_cell_text=timeout_cell_text,
            timeout_element_attribute=timeout_element_attribute,
        )

    row_data_list = process_table_rows(
        rows_element,
        rows_count,
        clean_text,
        extract_row_data_with_timeout,
        timeout_row_visible=timeout_row_visible,
    )

    # 将本页的所有行数据写入数据库（使用批量操作优化）
    success_count, error_count = save_page_data(
        row_data_list, thread_db, thread_id, use_batch=use_batch
    )

    return success_count, error_count
