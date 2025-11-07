"""CHICTR 数据抓取任务处理模块

提供线程级别的页面处理逻辑，包括数据库写入、页面抓取等功能。
"""

import os
import sys
import time
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from playwright.sync_api import sync_playwright

if TYPE_CHECKING:
    from playwright.sync_api import BrowserContext, Page

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.browser import (
    create_browser_page,
    clean_text,
)
from common.sqlite import SQLiteClient

from store import (
    insert_ctr_trials_if_not_exists,
    initialize_database,
    update_ctr_trials_is_download,
    batch_insert_or_update_ctr_trials,
)
from spiders.ctr.scraper.utils import (
    extract_row_data,
    get_table_rows,
    process_table_rows,
    build_result,
)
from spiders.ctr.scraper.log import (
    format_data_insert_success,
    format_data_exists,
    format_data_insert_error,
    format_page_range_start,
    format_page_start,
    format_page_complete,
    format_page_error,
    format_page_range_complete,
    format_listening_start,
    format_page_invalid,
    format_table_found,
    format_page_operation_error,
    format_context_access_error,
    format_context_exception,
    format_listening_timeout,
    format_stop_request,
    format_batch_insert_success,
    format_batch_update_success,
    format_batch_operation_fallback,
    format_tab_switch,
    format_database_close_error,
)
from common.browser import (
    create_browser_context_from_config,
    handle_browser_error,
    check_page_valid,
    check_context_valid,
    cleanup_browser_resources,
    is_browser_connection_error,
)
from spiders.ctr.scraper.error import (
    handle_listening_loop_error,
    log_exception_details,
    is_ignorable_exception,
)
from spiders.ctr.scraper.sleep import SleepManager
from spiders.ctr.scraper.retry import (
    RetryConfig,
    retry_with_backoff,
    is_retryable_error,
)
from spiders.ctr.scraper.constants import (
    BASE_URL,
    URL_PARAM_PAGE,
    URL_PARAM_PROJ_PREFIX,
    URL_PARAM_SEPARATOR,
    TABLE_SELECTOR,
    PAGE_LOAD_STATE_DOMCONTENTLOADED,
    PAGE_LOAD_STATE_LOAD,
    PAGE_LOAD_STATE_NETWORKIDLE,
    DEFAULT_PAGE_LOAD_STRATEGY,
    FIELD_REGISTRATION_NUMBER,
    DEFAULT_EMPTY_STRING,
)

logger = logging.getLogger(__name__)


def _save_page_data(
    row_data_list: List[dict],
    thread_db: SQLiteClient,
    thread_id: int,
    use_batch: bool = True,
) -> tuple[int, int]:
    """保存页面数据到数据库（支持批量操作优化）

    Args:
        row_data_list: 行数据列表
        thread_db: 数据库连接
        thread_id: 线程ID
        use_batch: 是否使用批量操作（默认 True）

    Returns:
        tuple: (成功数量, 失败数量)
    """
    if not row_data_list:
        return 0, 0

    # 优先使用批量操作（优化点 #3, #26）
    if use_batch:
        try:
            insert_count, update_count = batch_insert_or_update_ctr_trials(
                thread_db, row_data_list
            )

            success_count = insert_count + update_count

            # 记录批量操作日志（优化点 #10 - 日志格式统一）
            if insert_count > 0:
                logger.info(format_batch_insert_success(thread_id, insert_count))
            if update_count > 0:
                logger.info(format_batch_update_success(thread_id, update_count))

            return success_count, 0

        except Exception as e:
            # 批量操作失败，回退到逐条处理（兼容性）
            # 优化点 #10 - 日志格式统一：使用格式化函数
            logger.warning(format_batch_operation_fallback(thread_id, e))
            return _save_page_data_fallback(row_data_list, thread_db, thread_id)

    # 不使用批量操作，直接使用逐条处理
    return _save_page_data_fallback(row_data_list, thread_db, thread_id)


def _save_page_data_fallback(
    row_data_list: List[dict],
    thread_db: SQLiteClient,
    thread_id: int,
) -> tuple[int, int]:
    """保存页面数据到数据库（逐条处理，作为批量操作的降级方案）

    Args:
        row_data_list: 行数据列表
        thread_db: 数据库连接
        thread_id: 线程ID

    Returns:
        tuple: (成功数量, 失败数量)
    """
    success_count = 0
    error_count = 0

    for row_data in row_data_list:
        registration_number = row_data.get(
            FIELD_REGISTRATION_NUMBER, DEFAULT_EMPTY_STRING
        )

        try:
            inserted = insert_ctr_trials_if_not_exists(thread_db, row_data)
            if inserted:
                success_count += 1
                logger.info(format_data_insert_success(thread_id, registration_number))
            else:
                # 数据已存在，更新 is_download = 0（表示需要重新下载）
                update_ctr_trials_is_download(
                    thread_db, registration_number, is_download=0
                )
                logger.info(format_data_exists(thread_id, registration_number))
                success_count += 1
        except Exception as e:
            error_count += 1
            logger.error(format_data_insert_error(thread_id, registration_number, e))

    return success_count, error_count


def _process_single_page(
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
    success_count, error_count = _save_page_data(
        row_data_list, thread_db, thread_id, use_batch=use_batch
    )

    return success_count, error_count


def process_pages_range(
    start_page: int,
    end_page: int,
    thread_id: int,
    database_path: str,
    base_url: str,
    config: Dict,
) -> Dict:
    """处理指定范围的页面

    Args:
        start_page: 起始页面号
        end_page: 结束页面号
        thread_id: 线程ID
        database_path: 数据库文件路径
        base_url: 基础URL
        config: 配置字典

    Returns:
        dict: 处理结果
    """
    # 步骤1: 从配置中读取抓取器配置信息
    scraper_config = config.get("scraper", {})
    # 步骤2: 获取是否启用 WAL 模式的配置（用于提高 SQLite 并发性能）
    use_wal_mode = scraper_config.get("use_wal_mode", True)
    # 步骤2.1: 获取是否启用批量操作的配置（优化点 #3, #26）
    use_batch = scraper_config.get("db_batch_enabled", True)

    # 步骤2.5: 创建休眠管理器（从配置中读取休眠时间参数）
    sleep_manager = SleepManager.from_config(scraper_config)

    # 步骤2.6: 创建重试配置（从配置中读取重试参数，优化点 #13）
    retry_config = RetryConfig.from_config(scraper_config)

    # 步骤2.7: 获取浏览器重启重试配置（优化点 #5）
    browser_recreate_retry_config = {
        "browser_recreate_max_retries": scraper_config.get(
            "browser_recreate_max_retries", 3
        ),
        "browser_recreate_retry_interval": scraper_config.get(
            "browser_recreate_retry_interval", 2.0
        ),
        "browser_recreate_retry_backoff_factor": scraper_config.get(
            "browser_recreate_retry_backoff_factor", 1.5
        ),
        "browser_recreate_retry_max_interval": scraper_config.get(
            "browser_recreate_retry_max_interval", 15.0
        ),
    }

    # 步骤3: 在线程中创建独立的数据库连接（整个线程生命周期内复用）
    # 注意：每个线程必须使用独立的数据库连接，这是 SQLite 多线程操作的要求
    # 优化点 #3 - 数据库连接管理优化（已实现）：
    # 1. 使用统一的 initialize_database 函数，确保配置一致（WAL模式、busy_timeout等）
    # 2. 已实现批量写入操作（batch_insert_or_update_ctr_trials），使用事务批量提交
    # 3. 连接在整个线程生命周期内复用，减少连接创建开销
    # 注意：SQLite 多线程要求每个线程使用独立连接，这是 SQLite 的设计限制
    thread_db = initialize_database(database_path, use_wal_mode)

    # 步骤4: 记录线程开始处理页面范围的日志
    logger.info(format_page_range_start(thread_id, start_page, end_page))

    try:
        # 步骤5: 初始化统计变量，用于记录处理过程中的成功数、失败数和处理页数
        processed_count = 0
        total_success = 0
        total_error = 0

        # 步骤6: 在线程中创建独立的 Playwright 实例和浏览器（整个线程生命周期内复用）
        # 使用 with 语句确保资源正确释放
        # 优化点 #25 - 浏览器资源复用（已实现线程内复用）
        # 设计选择：每个线程保持独立的Browser，支持手动操作（如关闭某个线程的浏览器）
        # 当前实现：
        #   - 每个线程创建独立的Browser实例（支持手动操作和独立控制）
        #   - Browser在整个线程生命周期内复用（处理多个页面，避免重复创建）
        #   - 如果Browser崩溃或被手动关闭，会自动重新创建（handle_browser_error）
        # 可优化点：
        #   - 添加Browser健康检查机制，定期检查Browser是否正常
        #   - 优化Browser重建逻辑，减少重建开销
        #   - 添加Browser资源使用统计（内存、CPU等）
        #   - 考虑延迟创建Browser（仅在需要时创建）
        with sync_playwright() as playwright:
            # 步骤7: 根据配置创建浏览器和上下文（包含 viewport、user_agent 等设置）
            browser, context = create_browser_context_from_config(
                playwright, scraper_config
            )
            page = None

            try:
                # 步骤8: 创建浏览器页面对象，用于后续的页面操作
                page = create_browser_page(context)

                # 步骤9: 循环处理指定范围内的每个页面（从 start_page 到 end_page，包含两端）
                current_page = start_page
                while current_page <= end_page:
                    page_num = current_page
                    try:
                        # 步骤10: 记录开始处理当前页面的日志
                        logger.info(
                            format_page_start(thread_id, start_page, end_page, page_num)
                        )
                        # 步骤11: 处理单个页面（加载页面、提取数据、保存到数据库）
                        success_count, error_count = _process_single_page(
                            page,
                            context,
                            page_num,
                            base_url,
                            thread_db,
                            thread_id,
                            sleep_manager,
                            use_batch=use_batch,
                        )

                        # 步骤12: 累计统计信息（累加成功数、失败数，增加处理页数）
                        total_success += success_count
                        total_error += error_count
                        processed_count += 1
                        # 页面处理成功，重置退避计数器
                        sleep_manager.reset_backoff()
                        # 步骤13: 记录当前页面处理完成的日志（包含成功和失败数量）
                        logger.info(
                            format_page_complete(
                                thread_id,
                                start_page,
                                end_page,
                                page_num,
                                success_count,
                                error_count,
                            )
                        )
                        # 页面处理成功，继续下一个页面
                        current_page += 1

                    except (TimeoutError, RuntimeError, ValueError) as e:
                        # 步骤14: 处理页面处理过程中的异常（超时、运行时错误、值错误等）
                        # 优化点 #7 - 进程退出方式优化：异常被捕获并记录，继续处理下一个页面
                        # 优化点 #13 - 缺少重试机制：使用重试机制自动重试失败的操作

                        # 判断是否可重试
                        is_retryable, reason = is_retryable_error(e, retry_config)

                        if is_retryable and retry_config.max_retries > 0:
                            # 可重试，使用重试机制
                            logger.warning(
                                f"线程 {thread_id} 页面 {page_num} 处理失败（{reason}），"
                                f"将重试最多 {retry_config.max_retries} 次"
                            )

                            # 定义重试函数（使用闭包捕获变量）
                            def retry_process_page():
                                # 确保 page 不为 None
                                if page is None:
                                    raise RuntimeError("页面对象为 None，无法重试")
                                return _process_single_page(
                                    page,
                                    context,
                                    page_num,
                                    base_url,
                                    thread_db,
                                    thread_id,
                                    sleep_manager,
                                    use_batch=use_batch,
                                    timeout_config=scraper_config,
                                )

                            # 执行重试
                            success, result, retry_history = retry_with_backoff(
                                retry_process_page,
                                retry_config,
                                logger=logger,
                                context=f"处理页面 {page_num}",
                                thread_id=thread_id,
                            )

                            if success:
                                # 重试成功
                                success_count, error_count = result
                                total_success += success_count
                                total_error += error_count
                                processed_count += 1
                                sleep_manager.reset_backoff()
                                logger.info(
                                    format_page_complete(
                                        thread_id,
                                        start_page,
                                        end_page,
                                        page_num,
                                        success_count,
                                        error_count,
                                    )
                                )
                                current_page += 1
                                continue
                            else:
                                # 重试失败，记录重试历史
                                last_error = result
                                retry_count = len(
                                    [
                                        h
                                        for h in retry_history
                                        if h.get("status") == "failed"
                                    ]
                                )
                                logger.error(
                                    f"线程 {thread_id} 页面 {page_num} 处理失败，"
                                    f"已重试 {retry_count} 次：{type(last_error).__name__} - {str(last_error)}"
                                )
                                total_error += 1
                                current_page += 1
                                continue
                        else:
                            # 不可重试或未启用重试，直接跳过
                            total_error += 1
                            logger.error(
                                format_page_error(
                                    thread_id, start_page, end_page, page_num, e
                                )
                            )
                            logger.warning(
                                f"线程 {thread_id} 页面 {page_num} 处理失败，已跳过。"
                                f"失败原因：{type(e).__name__} - {str(e)}（{reason}）"
                            )
                            current_page += 1
                            continue

                    except SystemExit:
                        # 步骤15a: 捕获停止请求（SystemExit），退出循环
                        logger.warning(format_stop_request(thread_id))
                        break
                    except Exception as e:
                        # 步骤15: 捕获其他异常（包括浏览器相关的异常）
                        should_retry, (browser, context, page) = handle_browser_error(
                            e,
                            playwright,
                            scraper_config,
                            browser,
                            context,
                            page,
                            thread_id,
                            page_num,
                            retry_config=browser_recreate_retry_config,  # 优化点 #5
                        )

                        if should_retry:
                            # 浏览器已重新创建，重新处理当前页面（这本身就是一种重试）
                            continue
                        else:
                            # 非浏览器异常或重新创建失败，尝试使用重试机制（优化点 #13）
                            is_retryable, reason = is_retryable_error(e, retry_config)

                            if is_retryable and retry_config.max_retries > 0:
                                # 可重试，使用重试机制
                                logger.warning(
                                    f"线程 {thread_id} 页面 {page_num} 处理失败（{reason}），"
                                    f"将重试最多 {retry_config.max_retries} 次"
                                )

                                # 定义重试函数（使用闭包捕获变量）
                                def retry_process_page():
                                    # 确保 page 不为 None
                                    if page is None:
                                        raise RuntimeError("页面对象为 None，无法重试")
                                    return _process_single_page(
                                        page,
                                        context,
                                        page_num,
                                        base_url,
                                        thread_db,
                                        thread_id,
                                        sleep_manager,
                                        use_batch=use_batch,
                                        timeout_config=scraper_config,
                                    )

                                # 执行重试
                                success, result, retry_history = retry_with_backoff(
                                    retry_process_page,
                                    retry_config,
                                    logger=logger,
                                    context=f"处理页面 {page_num}",
                                    thread_id=thread_id,
                                )

                                if success:
                                    # 重试成功
                                    success_count, error_count = result
                                    total_success += success_count
                                    total_error += error_count
                                    processed_count += 1
                                    sleep_manager.reset_backoff()
                                    logger.info(
                                        format_page_complete(
                                            thread_id,
                                            start_page,
                                            end_page,
                                            page_num,
                                            success_count,
                                            error_count,
                                        )
                                    )
                                    current_page += 1
                                    continue
                                else:
                                    # 重试失败
                                    last_error = result
                                    retry_count = len(
                                        [
                                            h
                                            for h in retry_history
                                            if h.get("status") == "failed"
                                        ]
                                    )
                                    logger.error(
                                        f"线程 {thread_id} 页面 {page_num} 处理失败，"
                                        f"已重试 {retry_count} 次：{type(last_error).__name__} - {str(last_error)}"
                                    )
                                    total_error += 1
                                    current_page += 1
                                    continue
                            else:
                                # 不可重试或未启用重试，直接跳过
                                total_error += 1
                                logger.error(
                                    format_page_error(
                                        thread_id, start_page, end_page, page_num, e
                                    )
                                )
                                logger.warning(
                                    f"线程 {thread_id} 页面 {page_num} 处理失败，已跳过。"
                                    f"失败原因：{type(e).__name__} - {str(e)}（{reason}）"
                                )
                                current_page += 1
                                continue

                # 步骤16: 记录整个页面范围处理完成的日志（包含总页数、总成功数、总失败数）
                logger.info(
                    format_page_range_complete(
                        thread_id,
                        start_page,
                        end_page,
                        processed_count,
                        total_success,
                        total_error,
                    )
                )

                # 步骤17: 构建并返回处理结果字典（包含线程ID、页面范围、统计数据等）
                return build_result(
                    thread_id,
                    start_page=start_page,
                    end_page=end_page,
                    processed_count=processed_count,
                    success_count=total_success,
                    error_count=total_error,
                )

            finally:
                # 步骤18: 清理浏览器资源（关闭页面、上下文和浏览器，释放系统资源）
                # 优化点 #20 - 资源清理不完整：使用统一的资源清理函数，确保所有资源都被正确清理
                cleanup_browser_resources(browser, context, page, thread_id, logger)

    finally:
        # 步骤19: 关闭数据库连接（在整个线程处理完成后统一关闭，确保资源释放）
        # 优化点 #3：确保连接正确关闭，避免资源泄漏
        # 优化点 #10 - 日志格式统一：使用格式化函数
        try:
            if thread_db:
                thread_db.close()
        except Exception as e:
            logger.warning(format_database_close_error(thread_id, e))
