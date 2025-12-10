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
                # 例如：ctr_scraper.log -> ctr_scraper_202512100903.log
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


def format_page_range_start(thread_id: int, start_page: int, end_page: int) -> str:
    """格式化页面范围处理开始日志

    Args:
        thread_id: 线程ID
        start_page: 起始页
        end_page: 结束页

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 开始处理页面范围：第 {start_page} 页到第 {end_page} 页"


def format_page_start(
    thread_id: int, start_page: int, end_page: int, page_num: int
) -> str:
    """格式化单页处理开始日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        page_num: 当前页码

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} (范围: {start_page}-{end_page}) 开始处理第 {page_num} 页"


def format_page_complete(
    thread_id: int,
    start_page: int,
    end_page: int,
    page_num: int,
    success_count: int,
    error_count: int,
) -> str:
    """格式化单页处理完成日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        page_num: 当前页码
        success_count: 成功数量
        error_count: 失败数量

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} (范围: {start_page}-{end_page}) 完成第 {page_num} 页：成功={success_count}, 失败={error_count}"


def format_page_error(
    thread_id: int, start_page: int, end_page: int, page_num: int, error: Exception
) -> str:
    """格式化单页处理错误日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        page_num: 当前页码
        error: 错误对象

    Returns:
        str: 格式化后的日志消息
    """
    error_type = type(error).__name__
    return (
        f"线程 {thread_id} (范围: {start_page}-{end_page}) 处理第 {page_num} 页时出错: "
        f"{error_type} - {error}"
    )


def format_page_range_complete(
    thread_id: int,
    start_page: int,
    end_page: int,
    processed_count: int,
    total_success: int,
    total_error: int,
) -> str:
    """格式化页面范围处理完成日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        processed_count: 处理页数
        total_success: 总成功数
        total_error: 总失败数

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {thread_id} (范围: {start_page}-{end_page}) 处理完成："
        f"总页数={processed_count}, 成功={total_success}, 失败={total_error}"
    )


def format_database_close_error(thread_id: int, error: Exception) -> str:
    """格式化数据库关闭错误日志

    Args:
        thread_id: 线程ID
        error: 错误对象

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 关闭数据库连接时出错: {error}"


def format_browser_connection_error_exit(
    thread_id: int, start_page: int, end_page: int, processed_count: int
) -> str:
    """格式化浏览器连接错误退出日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        processed_count: 已处理页数

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {thread_id} (范围: {start_page}-{end_page}) 检测到浏览器连接错误，"
        f"已处理 {processed_count} 页，正在退出..."
    )


def format_browser_resources_cleared(thread_id: int) -> str:
    """格式化浏览器资源引用已清空日志

    Args:
        thread_id: 线程ID

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 已清空浏览器资源引用，准备返回结果..."


def format_result_built(thread_id: int) -> str:
    """格式化结果已构建日志

    Args:
        thread_id: 线程ID

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 结果已构建，正在退出函数..."


def format_cleanup_browser_resources_error(thread_id: int, error: Exception) -> str:
    """格式化清理浏览器资源异常日志

    Args:
        thread_id: 线程ID
        error: 异常对象

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {thread_id} 清理浏览器资源时发生异常（已忽略）："
        f"{type(error).__name__} - {str(error)}"
    )
