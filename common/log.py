"""
日志处理公共库

提供统一的日志配置和管理功能，供所有 apps 子程序使用。
"""

import configparser
import logging
from pathlib import Path
from typing import Any, Callable, Dict, Optional


def _add_handlers_from_config(
    logger: logging.Logger,
    config: configparser.ConfigParser,
    append_mode: bool = False,
    log_filename_override: Optional[str] = None,
) -> None:
    """
    根据配置文件为 logger 添加处理器（控制台和文件）。

    这是一个内部辅助函数，用于提取公共的处理器添加逻辑。

    Args:
        logger: 要处理的 logger 实例
        config: ConfigParser 对象，已读取配置文件
        append_mode: 文件处理器是否使用追加模式。默认为 False（覆盖模式）。
                    如果为 True，则使用追加模式，不会覆盖现有文件。
        log_filename_override: 可选的日志文件名覆盖值。如果提供，将覆盖配置文件中的 log_filename。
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
        # 如果提供了覆盖值，使用覆盖值；否则从配置文件读取
        if log_filename_override is not None:
            log_filename = log_filename_override
        else:
            log_filename = config.get("log", "log_filename", fallback="app.log")
        encoding = config.get("log", "encoding", fallback="utf-8")

        if log_dir_str:
            try:
                # 将字符串路径转换为 Path 对象
                log_dir = Path(log_dir_str)
                # 确保日志目录存在
                log_dir.mkdir(parents=True, exist_ok=True)

                # 日志文件路径（使用配置的 log_filename）
                log_file = log_dir / log_filename

                # 创建文件处理器（根据 append_mode 决定是覆盖还是追加）
                file_mode = "a" if append_mode else "w"
                file_handler = logging.FileHandler(log_file, mode=file_mode, encoding=encoding)
                file_handler.setLevel(level)
                file_handler.setFormatter(formatter)
                logger.addHandler(file_handler)
            except Exception as e:
                # 如果无法创建文件处理器，使用 print 输出错误信息
                print(f"警告: 无法创建日志文件: {e}")


def setup_logger_from_config(
    config: configparser.ConfigParser,
    logger_name: str,
    log_filename_override: Optional[str] = None,
) -> logging.Logger:
    """
    根据配置文件初始化日志对象。

    Args:
        config: ConfigParser 对象，已读取配置文件
        logger_name: logger 名称（通常是模块名，如 __name__）
        log_filename_override: 可选的日志文件名覆盖值。如果提供，将覆盖配置文件中的 log_filename。

    Returns:
        logging.Logger: 配置好的 logger 实例
    """
    logger = logging.getLogger(logger_name)

    # 确保 logger 不会被重复配置
    if logger.handlers:
        return logger

    # 从配置文件读取日志配置并添加处理器
    if config.has_section("log"):
        _add_handlers_from_config(logger, config, log_filename_override=log_filename_override)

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
        if isinstance(handler, logging.StreamHandler) and not isinstance(handler, logging.FileHandler):
            logger.removeHandler(handler)


def restore_handlers_from_config(
    logger: logging.Logger,
    config: configparser.ConfigParser,
    clear_all: bool = True,
    log_filename_override: Optional[str] = None,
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
        log_filename_override: 可选的日志文件名覆盖值。如果提供，将覆盖配置文件中的 log_filename。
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

    # 根据配置添加处理器（恢复时使用追加模式，避免覆盖已有日志）
    _add_handlers_from_config(logger, config, append_mode=True, log_filename_override=log_filename_override)


def run_worker_task(
    logger: logging.Logger,
    config: configparser.ConfigParser,
    app_name_value: str,
    section: str,
    run_func: Callable[[logging.Logger, configparser.ConfigParser], Dict[str, Any]],
    add_blank_lines: bool = True,
) -> Optional[Dict[str, Any]]:
    """
    执行 worker 任务的通用函数。

    此函数封装了执行 worker 任务的通用流程：
    1. 记录分隔线
    2. 从配置获取任务名称和启用状态
    3. 构建完整的应用名称
    4. 为 worker 创建独立的 logger（使用 worker 专用的日志名称和 log_filename）
    5. 如果启用，执行任务并记录结果
    6. 如果禁用，记录跳过信息
    7. 可选：在任务结束后打印3行空白（用于分隔多个任务）

    Args:
        logger: 主日志对象（用于记录任务启用/禁用等信息）
        config: 配置对象
        app_name_value: 应用名称
        section: 配置节点名称（如 "scraper", "download"）
        run_func: 要执行的函数，接收 (logger, config) 参数，返回结果字典
                  logger 是 worker 专用的 logger，使用独立的日志名称和文件
        add_blank_lines: 是否在任务结束后打印3行空白，默认为 True

    Returns:
        如果任务已启用并执行，返回结果字典；如果任务已禁用，返回 None

    Raises:
        ValueError: 如果配置中缺少 name 字段或 name 为空
    """
    logger.info("=" * 60)

    # 从配置获取任务名称
    try:
        name = config.get(section, "name")
        if not name or not name.strip():
            raise ValueError(f"配置节点 [{section}] 的 name 字段为空")
    except (configparser.NoSectionError, configparser.NoOptionError) as e:
        logger.error(f"配置节点 [{section}] 缺少 name 字段: {e}")
        raise ValueError(f"配置节点 [{section}] 缺少 name 字段") from e

    app_name = f"{app_name_value}-{name}"
    enabled = config.getboolean(section, "enabled", fallback=True)

    if enabled:
        logger.info(f"[{app_name}] 任务已启用")
        logger.info("-" * 60)

        # 为 worker 创建独立的 logger，使用 worker 专用的日志名称和 log_filename
        # 从 worker 配置节点读取 log_filename（如果存在）
        worker_log_filename = None
        if config.has_section(section):
            worker_log_filename = config.get(section, "log_filename", fallback=None)
            if worker_log_filename:
                worker_log_filename = worker_log_filename.strip()
                if not worker_log_filename:
                    worker_log_filename = None

        # 创建 worker 专用的 logger
        worker_logger = setup_logger_from_config(
            config=config,
            logger_name=app_name,
            log_filename_override=worker_log_filename,
        )

        # 将 worker 专用的 logger 传给 run_func
        result = run_func(worker_logger, config)
        logger.info(
            f"{name}: 状态=%s, 总数=%d, 成功=%d, 跳过=%d, 失败=%d",
            "成功" if result.get("ok") else "异常",
            result.get("total", 0),
            result.get("inserted", 0),
            result.get("skipped", 0),
            result.get("error", 0),
        )
    else:
        logger.info(f"[{app_name}] 任务已禁用")
        result = None
    logger.info("=" * 60)
    # 如果启用，在任务结束后打印3行空白（用于分隔多个任务）
    if add_blank_lines:
        logger.info("")
        logger.info("")
        logger.info("")

    return result


def log_worker_start(
    logger: logging.Logger,
    app_name: str,
    config_path: Path,
) -> None:
    """
    记录 worker 启动日志。

    此函数用于 worker 的 main.py 文件中，记录任务开始执行的日志信息。
    使用 "=" * 60 作为分隔线（因为这是 main.py 文件）。

    Args:
        logger: 日志对象
        app_name: 完整的应用名称（如 "CFDI临床试验机构备案数据-数据抓取"）
        config_path: 配置文件路径
    """
    logger.info("=" * 60)
    logger.info(f"[{app_name}] worker 启动")
    logger.info("=" * 60)
    logger.info(f"配置文件路径: {config_path}")


def log_worker_result(
    logger: logging.Logger,
    app_name: str,
    result: Dict[str, Any],
) -> None:
    """
    记录 worker 执行结果日志。

    此函数用于 worker 的 main.py 文件中，记录任务执行完成后的详细结果信息。
    使用 "=" * 60 作为分隔线（因为这是 main.py 文件）。

    Args:
        logger: 日志对象
        app_name: 完整的应用名称（如 "CFDI临床试验机构备案数据-数据抓取"）
        result: 执行结果字典，包含 ok, total, inserted, skipped, error 等字段
        task_type: 任务类型描述（如 "抓取任务"、"解析任务"、"下载任务" 等）
    """
    # 解析执行结果
    status = "成功" if result.get("ok", False) else "异常"
    total = result.get("total", 0)
    inserted = result.get("inserted", 0)
    skipped = result.get("skipped", 0)
    error = result.get("error", 0)

    # 计算成功率
    success_rate = ((inserted / total) * 100) if total > 0 else 0.0

    # 记录详细执行结果
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 执行完成")
    logger.info("-" * 60)
    logger.info(f"  执行状态: {status}")
    logger.info(f"  总任务数: {total}")
    logger.info(f"  成功处理: {inserted}")
    logger.info(f"  跳过处理: {skipped}")
    logger.info(f"  处理失败: {error}")
    logger.info(f"  成功率: {success_rate:.2f}%")
    logger.info("=" * 60)
    logger.info(f"[{app_name}] worker 结束")
    logger.info("=" * 60)
