"""CHICTR 下载任务管理模块

提供浏览器生命周期管理、任务协调等功能。
"""

import os
import sys
from pathlib import Path
from typing import Dict, List, Tuple, TYPE_CHECKING, Optional, Any

from playwright.sync_api import sync_playwright  # type: ignore

if TYPE_CHECKING:
    from playwright.sync_api import BrowserContext

# TODO #1: sys.path重复插入 - 统一在入口文件处理，或使用相对导入
# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.browser import (  # type: ignore
    create_browser_context_from_config,
    cleanup_browser_resources,
)
from common.sqlite import DatabaseConfig, SQLiteClient  # type: ignore

from utils.database import (
    get_ctr_trials_undownloaded_data,
    update_ctr_trials_is_download,
    batch_update_ctr_trials_is_download,
)
from utils.page import download_and_save_page, open_pages
from utils.log import (
    format_thread_start,
    format_trial_complete,
    format_batch_update_success,
    format_batch_update_fallback,
    format_update_is_download_error,
    format_database_close_error,
)
from utils.constants import (
    RESULT_KEY_THREAD_ID,
    RESULT_KEY_START_INDEX,
    RESULT_KEY_END_INDEX,
    RESULT_KEY_TOTAL_PROCESSED,
    RESULT_KEY_SUCCESS_COUNT,
    RESULT_KEY_ERROR_COUNT,
    RESULT_KEY_STATUS,
    RESULT_STATUS_COMPLETED,
)


def build_result(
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
        RESULT_KEY_THREAD_ID: thread_id,
        RESULT_KEY_START_INDEX: start_index,
        RESULT_KEY_END_INDEX: end_index,
        RESULT_KEY_TOTAL_PROCESSED: total_processed,
        RESULT_KEY_SUCCESS_COUNT: success_count,
        RESULT_KEY_ERROR_COUNT: error_count,
        RESULT_KEY_STATUS: RESULT_STATUS_COMPLETED,
    }


# TODO #2: 配置字典传递过多 - 使用dataclass或TypedDict定义配置结构
def create_browser_context(playwright, download_config: Dict):  # TODO #2: 配置字典传递过多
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


# TODO #3: 函数参数过多 - 封装为配置对象或使用**kwargs配合类型检查
def process_trial_batch(
    context: "BrowserContext",
    page_trials: List[Tuple[str, str]],
    base_url: str,
    download_path: Path,
    thread_db: SQLiteClient,
    thread_id: int,
    logger: logging.Logger,
    trials_pbar: Optional[Any] = None,  # TODO #18: 类型提示不完整 - 补充完整类型提示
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
        logger: 日志对象
        trials_pbar: 进度条对象（可选），用于更新下载进度
        use_batch: 是否使用批量更新（默认 True）
        timeout_page_load: 页面加载超时时间（毫秒）
        page_load_strategy: 页面加载等待策略

    Returns:
        tuple: (成功数量, 失败数量)
    """
    # 打开所有标签页（传入超时配置和页面加载策略）
    pages = open_pages(
        context,
        page_trials,
        base_url,
        logger,
        timeout_page_load=timeout_page_load,
        page_load_strategy=page_load_strategy,
    )

    # 逐个处理每个页面
    success_count = 0
    error_count = 0
    success_reg_numbers = []  # 收集成功的注册号（用于批量更新）

    for registration_number, trial_id, page in pages:
        success = download_and_save_page(
            page,
            registration_number,
            download_path,
            thread_db,
            thread_id,
            logger,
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
                except Exception as e:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
                    logger.warning(
                        format_update_is_download_error(
                            thread_id, registration_number, e
                        )
                    )
        else:
            error_count += 1

        # 更新进度条
        if trials_pbar:
            trials_pbar.update(1)
            trials_pbar.set_postfix(成功=success_count, 失败=error_count)

    # 批量更新成功的记录
    if use_batch and success_reg_numbers:
        try:
            updated = batch_update_ctr_trials_is_download(
                thread_db, success_reg_numbers, is_download=1
            )
            logger.info(format_batch_update_success(thread_id, updated))
        except Exception as e:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
            logger.warning(format_batch_update_fallback(thread_id, e))
            # 回退到逐条更新
            for reg_num in success_reg_numbers:
                try:
                    update_ctr_trials_is_download(thread_db, reg_num, 1)
                except Exception:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
                    pass

    return success_count, error_count


# TODO #3: 函数参数过多 - 封装为配置对象或使用**kwargs配合类型检查
def process_trials_range(
    start_index: int,
    end_index: int,
    thread_id: int,
    database_path: str,
    base_url: str,
    download_path: Path,
    download_config: Dict,  # TODO #2: 配置字典传递过多
    logger: logging.Logger,
    trials_pbar: Optional[Any] = None,  # TODO #18: 类型提示不完整
) -> Dict:  # TODO #18: 类型提示不完整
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
        download_config: 下载配置字典
        logger: 日志对象
        trials_pbar: 进度条对象（可选），用于更新下载进度

    Returns:
        dict: 处理结果
    """
    # 步骤1: 记录线程开始处理的日志
    logger.info(format_thread_start(thread_id, start_index, end_index))

    # 步骤2: 转换为绝对路径（目录已在 run.py 中创建）
    download_path_abs = Path(download_path).resolve()

    # TODO #16: 数据库连接未使用上下文管理器 - 使用上下文管理器确保资源释放
    # TODO #5: 数据库连接复用不足 - 考虑连接池或优化批量操作大小
    # 步骤3: 在线程中创建独立的数据库连接（整个线程生命周期内复用）
    # 注意：每个线程必须使用独立的数据库连接，这是 SQLite 多线程操作的要求
    use_wal_mode = download_config.get("use_wal_mode", True)
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
    )
    thread_db = SQLiteClient(database_path, config)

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
        page_size = download_config.get("page_size", 10)  # 分页大小（每批处理的记录数）
        # 步骤6.1: 获取是否启用批量操作的配置
        use_batch = download_config.get("db_batch_enabled", True)
        # 步骤6.2: 获取超时时间配置
        timeout_page_load_download = download_config.get(
            "timeout_page_load_download", 30000
        )

        # 步骤7: 初始化统计变量，用于记录处理过程中的成功数、失败数和处理总数
        total_processed = 0
        total_success = 0
        total_error = 0

        # TODO #17: Playwright实例生命周期管理 - 考虑共享Playwright实例（需注意线程安全）
        # 步骤8: 在线程中创建独立的 Playwright 实例和浏览器（整个线程生命周期内复用）
        # 使用 with 语句确保资源正确释放
        with sync_playwright() as playwright:
            # 步骤9: 根据配置创建浏览器和上下文（包含 viewport、user_agent 等设置）
            browser, context = create_browser_context(playwright, download_config)

            try:
                # 步骤10: 按分页循环处理数据（每批处理 page_size 条记录）
                for page_start in range(0, total_count, page_size):
                    # 步骤11: 计算当前批次的结束位置（确保不超过总数据量）
                    page_end = min(page_start + page_size, total_count)
                    # 步骤12: 获取当前批次的数据切片
                    page_trials = all_trials[page_start:page_end]

                    # 步骤13: 处理一批数据（打开标签页、下载页面、保存文件、更新数据库）
                    # 从配置读取页面加载策略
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
                        logger,
                        trials_pbar=trials_pbar,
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
                # TODO #15: 浏览器资源清理顺序 - 使用上下文管理器确保资源释放
                # 步骤16: 清理浏览器资源（关闭上下文和浏览器，释放系统资源）
                # 使用 common.browser 中的统一函数（供所有程序公用）
                cleanup_browser_resources(browser, context, None, thread_id, logger)
    finally:
        # TODO #16: 数据库连接未使用上下文管理器 - 使用上下文管理器确保资源释放
        # 步骤17: 关闭数据库连接（在整个线程处理完成后统一关闭，确保资源释放）
        # 确保连接正确关闭，避免资源泄漏
        try:
            if thread_db:
                thread_db.close()
        except Exception as e:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
            logger.warning(format_database_close_error(thread_id, e))
