import configparser
import logging
from datetime import datetime
from pathlib import Path


def _add_handlers_from_config(
    logger: logging.Logger, config: configparser.ConfigParser
) -> None:
    """
    根据配置文件为 logger 添加处理器（控制台和文件）。

    这是一个内部辅助函数，用于提取公共的处理器添加逻辑。

    Args:
        logger: 要处理的 logger 实例
        config: ConfigParser 对象，已读取配置文件
    """
    # 从配置文件读取日志配置
    if not config.has_section("log"):
        return

    # 日志级别字符串到 logging 级别的映射
    level_map = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
        "CRITICAL": logging.CRITICAL,
    }

    # 获取日志级别
    level_str = config.get("log", "level", fallback="INFO").upper()
    level = level_map.get(level_str, logging.INFO)

    # 设置日志级别
    logger.setLevel(level)

    # 日志格式
    format_str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    date_format = "%Y-%m-%d %H:%M:%S"
    formatter = logging.Formatter(fmt=format_str, datefmt=date_format)

    # 控制台处理器
    console = config.getboolean("log", "console", fallback=True)
    if console:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    # 文件处理器
    file = config.getboolean("log", "file", fallback=True)
    if file:
        log_dir_str = config.get("log", "log_dir", fallback="")
        log_filename = config.get("log", "log_filename", fallback="app.log")
        encoding = config.get("log", "encoding", fallback="utf-8")

        if log_dir_str:
            try:
                # 将字符串路径转换为 Path 对象
                log_dir = Path(log_dir_str)
                # 确保日志目录存在
                log_dir.mkdir(parents=True, exist_ok=True)

                # 生成带日期时间后缀的日志文件名
                # 格式：原文件名_YYYYMMDDHHMM.扩展名
                # 例如：cde_scraper.log -> cde_scraper_202512100903.log
                log_path = Path(log_filename)
                timestamp = datetime.now().strftime("%Y%m%d%H%M")
                if log_path.suffix:
                    # 有扩展名的情况
                    log_filename_with_timestamp = (
                        f"{log_path.stem}_{timestamp}{log_path.suffix}"
                    )
                else:
                    # 无扩展名的情况
                    log_filename_with_timestamp = f"{log_filename}_{timestamp}"

                # 日志文件路径
                log_file = log_dir / log_filename_with_timestamp

                # 创建文件处理器（追加模式）
                file_handler = logging.FileHandler(log_file, encoding=encoding)
                file_handler.setLevel(level)
                file_handler.setFormatter(formatter)
                logger.addHandler(file_handler)
            except Exception as e:
                # 如果无法创建文件处理器，使用 print 输出错误信息
                print(f"警告: 无法创建日志文件: {e}")


def setup_logger_from_config(
    config: configparser.ConfigParser, logger_name: str
) -> logging.Logger:
    """
    根据配置文件初始化日志对象。

    Args:
        config: ConfigParser 对象，已读取配置文件
        logger_name: logger 名称（通常是模块名，如 __name__）

    Returns:
        logging.Logger: 配置好的 logger 实例
    """
    logger = logging.getLogger(logger_name)

    # 确保 logger 不会被重复配置
    if logger.handlers:
        return logger

    # 从配置文件读取日志配置并添加处理器
    if config.has_section("log"):
        _add_handlers_from_config(logger, config)

    return logger


def remove_console_handlers(logger: logging.Logger) -> None:
    """
    移除 logger 中的所有控制台处理器（StreamHandler），但保留文件处理器（FileHandler）。

    此函数用于在需要仅保留文件日志的场景中，移除控制台输出。
    例如：当使用 tqdm 显示进度条时，需要移除控制台日志以避免干扰进度条显示。

    注意：FileHandler 继承自 StreamHandler，所以需要明确排除 FileHandler。

    Args:
        logger: 要处理的 logger 实例
    """
    for handler in list(logger.handlers):
        if isinstance(handler, logging.StreamHandler) and not isinstance(
            handler, logging.FileHandler
        ):
            logger.removeHandler(handler)


def restore_handlers_from_config(
    logger: logging.Logger, config: configparser.ConfigParser, clear_all: bool = True
) -> None:
    """
    根据配置文件恢复 logger 的 handler 设置。

    此函数用于在运行时根据配置重新设置 logger 的处理器。
    例如：在移除控制台处理器后，需要根据配置重新恢复所有 handler。

    Args:
        logger: 要处理的 logger 实例
        config: ConfigParser 对象，已读取配置文件
        clear_all: 是否在恢复前清除所有现有的 handler。默认为 True。
                   如果为 False，则只清除控制台和文件处理器，保留其他类型的 handler。
    """
    # 从配置文件读取日志配置
    if not config.has_section("log"):
        return

    # 清除现有的 handler
    if clear_all:
        # 清除所有 handler
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
    else:
        # 只清除控制台和文件处理器
        for handler in list(logger.handlers):
            if isinstance(handler, (logging.StreamHandler, logging.FileHandler)):
                logger.removeHandler(handler)

    # 根据配置添加处理器
    _add_handlers_from_config(logger, config)


# =============================================================================
# 日志格式化函数
# =============================================================================


def format_task_range_start(worker_id: int, start_index: int, end_index: int) -> str:
    """格式化任务范围开始执行日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（包含）
        end_index: 结束位置（包含）

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {worker_id} 范围[{start_index}-{end_index}] 开始执行"


def format_task_range_complete(
    worker_id: int,
    start_index: int,
    end_index: int,
    processed_count: int,
    success_count: int,
    fail_count: int,
) -> str:
    """格式化任务范围完成日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（包含）
        end_index: 结束位置（包含）
        processed_count: 已处理数量
        success_count: 成功数量
        fail_count: 失败数量

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 完成处理: "
        f"成功 {success_count}, 失败 {fail_count}, 总计 {processed_count}"
    )


def format_task_range_interrupted(
    worker_id: int,
    start_index: int,
    end_index: int,
    processed_count: int,
    total_pages: int,
) -> str:
    """格式化任务范围因用户中断退出日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（包含）
        end_index: 结束位置（包含）
        processed_count: 已处理数量
        total_pages: 总数量

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 因用户中断退出: "
        f"已完成 {processed_count}/{total_pages} 页"
    )


def format_page_save_success(
    worker_id: int,
    start_index: int,
    end_index: int,
    page_num: int,
    filepath: str,
) -> str:
    """格式化页面保存成功日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        page_num: 当前页面号
        filepath: 保存的文件路径

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 当前第{page_num}项 "
        f"页面已保存到: {filepath}"
    )


def format_page_process_success(
    worker_id: int, start_index: int, end_index: int, page_num: int
) -> str:
    """格式化页面处理成功日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        page_num: 当前页面号

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 当前第{page_num}项 处理成功"
    )


def format_page_process_error(
    worker_id: int,
    start_index: int,
    end_index: int,
    page_num: int,
    error: Exception,
) -> str:
    """格式化页面处理错误日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        page_num: 当前页面号
        error: 错误对象

    Returns:
        str: 格式化后的日志消息
    """
    error_type = type(error).__name__
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 当前第{page_num}项 处理失败: "
        f"{error_type} - {error}"
    )


def format_page_none_error(
    worker_id: int, start_index: int, end_index: int, page_num: int
) -> str:
    """格式化页面对象为 None 错误日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        page_num: 当前页面号

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 页面对象为 None，"
        f"无法处理第 {page_num} 页，跳过"
    )


def format_shutdown_signal_detected(
    worker_id: int, start_index: int, end_index: int
) -> str:
    """格式化检测到关闭信号日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 检测到关闭信号，正在退出..."
    )


def format_browser_connection_error(
    worker_id: int, start_index: int, end_index: int
) -> str:
    """格式化浏览器连接错误日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 检测到浏览器连接错误，"
        f"通知所有线程退出"
    )


def format_cleanup_browser_resources_error(
    worker_id: int, start_index: int, end_index: int, error: Exception
) -> str:
    """格式化清理浏览器资源异常日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        error: 异常对象

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 清理浏览器资源时发生异常: "
        f"{type(error).__name__} - {error}"
    )


def format_cleanup_duration_warning(
    worker_id: int, start_index: int, end_index: int, duration_ms: int
) -> str:
    """格式化资源清理耗时警告日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        duration_ms: 清理耗时（毫秒）

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {worker_id} 范围[{start_index}-{end_index}] 资源清理耗时较长: {duration_ms}ms"


def format_task_end(
    worker_id: int, start_index: int, end_index: int, processed_count: int
) -> str:
    """格式化任务结束日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        processed_count: 已处理数量

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {worker_id} 范围[{start_index}-{end_index}] 结束线程，共处理 {processed_count} 个"


def format_unhandled_exception(
    worker_id: int, start_index: int, end_index: int, error: Exception
) -> str:
    """格式化未处理异常日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        error: 异常对象

    Returns:
        str: 格式化后的日志消息
    """
    error_type = type(error).__name__
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 发生未处理的异常: "
        f"{error_type} - {error}"
    )


def format_thread_assignment(
    worker_id: int, start_index: int, end_index: int, count: int
) -> str:
    """格式化线程分配日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置
        end_index: 结束位置
        count: 分配的数量

    Returns:
        str: 格式化后的日志消息
    """
    return f"分配线程 {worker_id} 处理范围[{start_index}-{end_index}]，共 {count} 个"


def format_thread_wait_start(remaining_count: int) -> str:
    """格式化开始等待线程完成日志

    Args:
        remaining_count: 剩余线程数

    Returns:
        str: 格式化后的日志消息
    """
    return f"开始等待所有线程完成，剩余线程数: {remaining_count}"


def format_thread_execution_error(
    worker_id: int | None,
    start_index: int | None,
    end_index: int | None,
    error: Exception,
    remaining_count: int,
    cancelled: bool = False,
) -> str:
    """格式化线程执行异常日志

    Args:
        worker_id: 工作线程 ID（可能为空）
        start_index: 起始位置（可能为空）
        end_index: 结束位置（可能为空）
        error: 异常对象
        remaining_count: 剩余线程数
        cancelled: 是否为被取消的 future

    Returns:
        str: 格式化后的日志消息
    """
    error_type = type(error).__name__
    range_info = (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] "
        if worker_id is not None and start_index is not None and end_index is not None
        else ""
    )
    status_prefix = "线程被取消" if cancelled else "线程执行异常"
    return (
        f"{range_info}{status_prefix}: {error_type} - {error}, "
        f"剩余: {remaining_count}"
    )