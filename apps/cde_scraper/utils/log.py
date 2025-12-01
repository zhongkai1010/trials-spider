import configparser
import logging
from pathlib import Path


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

    # 从配置文件读取日志配置
    if not config.has_section("log"):
        # 如果没有 log 配置节，返回一个基本的 logger
        return logger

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

                # 日志文件路径
                log_file = log_dir / log_filename

                # 创建文件处理器（追加模式）
                file_handler = logging.FileHandler(log_file, encoding=encoding)
                file_handler.setLevel(level)
                file_handler.setFormatter(formatter)
                logger.addHandler(file_handler)
            except Exception as e:
                # 如果无法创建文件处理器，使用 print 输出错误信息
                print(f"警告: 无法创建日志文件: {e}")

    return logger
