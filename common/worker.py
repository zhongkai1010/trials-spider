import asyncio
import logging
import os
import sys
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Callable, Coroutine, Dict, Iterable, Optional

from common.config import get_config_worker_name, load_config
from common.constants import (
    DATABASE_BUSY_TIMEOUT_MS,
    DATABASE_CREATE_IF_NOT_EXISTS,
    DATABASE_DB_MAX_RETRIES,
    DATABASE_DB_RETRY_DELAY,
    DATABASE_PATH,
    DATABASE_SECTION,
    DATABASE_USE_WAL_MODE,
    RESULT_ERROR,
    RESULT_INSERTED,
    RESULT_OK,
    RESULT_SKIPPED,
    RESULT_TOTAL,
    WORKER_ENABLED,
    WORKER_NAME,
)
from common.database import DatabaseConfig, TableCreator, initialize_database_and_table
from common.log import get_logger_from_config


def worker_main(
    section: str,
    config_path: Path,
    run_func: Callable[[str, ConfigParser, logging.Logger], Dict[str, Any]],
    desc: Optional[str] = None,
    encoding: str = "utf-8",
) -> None:
    """
    worker 主函数，负责初始化日志系统、加载配置文件、启动任务、记录任务结束日志。
    执行流程：
        1. 加载配置文件
        2. 初始化日志系统
        3. 记录任务开始日志
        4. 启动任务
        5. 记录任务结束日志
        6. 处理用户中断和其他异常
        7. 记录任务结束日志
    Args:
        config_path: 配置文件路径
        section: worker 配置节点
        run_func: 任务执行函数
        desc: 描述
        encoding: 编码
    """
    logger = logging.getLogger(__name__)
    worker_name = desc if desc and desc.strip() else section

    # 步骤1: 加载配置文件
    try:
        config = load_config(config_path, encoding)
        name = config.get(section, WORKER_NAME, fallback="")
        if name and name.strip():
            worker_name = f"{worker_name}-{name}"
    except FileNotFoundError as exc:
        logger.error(f"worker_main: {worker_name}Worker,配置文件不存在: {exc}")
        sys.exit(1)
    except Exception as exc:
        logger.error(f"worker_main: {worker_name}Worker,配置文件加载失败: {exc}")
        sys.exit(1)

    # 步骤2: 初始化日志系统
    try:
        logger = get_logger_from_config(config, section)
    except Exception as exc:
        print(f"worker_main: {worker_name}Worker,获取日志对象失败: {exc}")
        sys.exit(1)

    # 步骤3: 启动任务
    logger.info("=" * 60)
    logger.info(f"[{worker_name}] worker 启动")
    logger.info("=" * 60)
    logger.info(f"配置文件路径: {config_path}")

    try:
        # 步骤4: 执行任务
        result = run_func(section, config, logger)
        status = "成功" if result.get(RESULT_OK, False) else "异常"
        total = result.get(RESULT_TOTAL, 0)
        inserted = result.get(RESULT_INSERTED, 0)
        skipped = result.get(RESULT_SKIPPED, 0)
        error = result.get(RESULT_ERROR, 0)
        # 4.1: 计算成功率
        success_rate = ((inserted / total) * 100) if total > 0 else 0.0

        # 步骤5: 记录详细执行结果
        logger.info("-" * 60)
        logger.info(f"[{worker_name}] 执行完成")
        logger.info("-" * 60)
        logger.info(f"  执行状态: {status}")
        logger.info(f"  总任务数: {total}")
        logger.info(f"  成功处理: {inserted}")
        logger.info(f"  跳过处理: {skipped}")
        logger.info(f"  处理失败: {error}")
        logger.info(f"  成功率: {success_rate:.2f}%")

    except KeyboardInterrupt:
        # 步骤6: 处理用户中断
        logger.warning(f"worker_main: {worker_name}Worker,收到用户中断信号（Ctrl+C）")
        sys.stderr.write(f"worker_main: {worker_name}Worker,程序被用户中断\n")
        os._exit(1)
    except Exception as exc:
        # 步骤7: 处理其他异常
        logger.error(f"worker_main: {worker_name}Worker,执行过程中发生错误: {exc}", exc_info=True)
        sys.stderr.write(f"worker_main: {worker_name}Worker,执行错误: {exc}\n")
        sys.exit(1)
    finally:
        # 步骤8: 记录任务结束日志
        logger.info("=" * 60)
        logger.info(f"[{worker_name}] worker 结束")
        logger.info("=" * 60)


def worker_mian_run(
    section: str,
    run_func: Callable[[str, ConfigParser], Dict[str, Any]],
    logger: logging.Logger,
    config: ConfigParser,
    add_blank_lines: bool = True,
) -> Optional[Dict[str, Any]]:
    """
    worker 运行函数，负责加载配置文件、创建 logger、执行任务、记录任务结束日志。
    Args:
        name: worker 名称
        run_func: 任务执行函数
        add_blank_lines: 是否添加空白行
        config_path: 配置文件路径
        logger: 日志对象
        encoding: 编码
    """
    run_name = section

    # 从配置文件读取 app_name
    try:
        name = get_config_worker_name(section, config)
        run_name = f"{run_name}-{name}"
    except KeyError as exc:
        raise KeyError(f"worker_run: {run_name},配置文件中缺少 {exc} 字段") from exc

    # 记录任务开始日志
    logger.info("=" * 60)
    enabled = config.get(section, WORKER_ENABLED, fallback=True)

    if enabled:
        logger.info(f"[{run_name}] 任务已启用")
        logger.info("-" * 60)

        # 将 worker 专用的 logger 传给 run_func
        result = run_func(section, config)
        logger.info(
            f"{run_name}: 状态=%s, 总数=%d, 成功=%d, 跳过=%d, 失败=%d",
            "成功" if result.get(RESULT_OK, False) else "异常",
            result.get(RESULT_TOTAL, 0),
            result.get(RESULT_INSERTED, 0),
            result.get(RESULT_SKIPPED, 0),
            result.get(RESULT_ERROR, 0),
        )
    else:
        logger.info(f"[{run_name}] 任务已禁用")
        result = None
    # 记录任务结束日志
    logger.info("=" * 60)

    # 如果启用，在任务结束后打印3行空白（用于分隔多个任务）
    if add_blank_lines:
        logger.info("")
        logger.info("")
        logger.info("")

    return result


def worker_run_async(
    section: str,
    config: ConfigParser,
    run_func: Callable[[str, ConfigParser, logging.Logger], Coroutine[Any, Any, Dict[str, Any]]],
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """
    worker 运行函数，负责加载配置文件、创建 logger、执行任务、记录任务结束日志。
    Args:
        section: worker 名称
        config: 配置对象
    """
    # 如果 logger 为空，则创建 logger
    if logger is None:
        logger = get_logger_from_config(config, section)
    else:
        logger = logger

    # 获取任务名称
    name = get_config_worker_name(section, config)

    # 记录任务开始日志
    logger.info(f"[{name}] 开始执行")
    logger.info("-" * 60)
    result = {
        "ok": False,
        "total": 0,
        "inserted": 0,
        "skipped": 0,
        "error": 0,
    }
    try:
        # 执行异步抓取任务
        result = asyncio.run(run_func(section, config, logger))
    except KeyboardInterrupt:
        logger.warning(f"[{name}] 任务被用户中断")
        result = {
            "ok": False,
            "total": 0,
            "inserted": 0,
            "skipped": 0,
            "error": 1,
        }
    except Exception as e:
        logger.error(f"[{name}] 任务执行失败: {e}", exc_info=True)
        result = {
            "ok": False,
            "total": 0,
            "inserted": 0,
            "skipped": 0,
            "error": 1,
        }
    finally:
        logger.info("-" * 60)
        logger.info(f"[{name}] 结束执行")
        logger.info("-" * 60)

    return result


def worker_run(
    section: str,
    config: ConfigParser,
    run_func: Callable[[str, ConfigParser, logging.Logger], Dict[str, Any]],
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """
    worker 运行函数，负责加载配置文件、创建 logger、执行任务、记录任务结束日志。
    Args:
        section: worker 名称
        config: 配置对象
        run_func: 任务执行函数
    """
    # 如果 logger 为空，则创建 logger
    if logger is None:
        logger = get_logger_from_config(config, section)
    else:
        logger = logger

    # 获取任务名称
    name = get_config_worker_name(section, config)

    # 记录任务开始日志
    logger.info(f"[{name}] 开始执行")
    logger.info("-" * 60)

    result = {
        "ok": False,
        "total": 0,
        "inserted": 0,
        "skipped": 0,
        "error": 0,
    }
    # 执行任务
    try:
        result = run_func(section, config, logger)
    except KeyboardInterrupt:
        logger.warning(f"[{name}] 任务被用户中断")
        result = {
            "ok": False,
            "total": 0,
            "inserted": 0,
            "skipped": 0,
            "error": 1,
        }
    except Exception as e:
        logger.error(f"[{name}] 任务执行失败: {e}", exc_info=True)
        result = {
            "ok": False,
            "total": 0,
            "inserted": 0,
            "skipped": 0,
            "error": 1,
        }
    finally:
        logger.info("-" * 60)
        logger.info(f"[{name}] 结束执行")
        logger.info("-" * 60)

    return result


def run_with_database(
    config: ConfigParser,
    table_creators: Iterable[TableCreator],
    logger: logging.Logger,
) -> None:
    database_config = DatabaseConfig(
        database_path=config.get(DATABASE_SECTION, DATABASE_PATH, fallback=""),
        create_if_not_exists=config.getboolean(DATABASE_SECTION, DATABASE_CREATE_IF_NOT_EXISTS, fallback=True),
        use_wal_mode=config.getboolean(DATABASE_SECTION, DATABASE_USE_WAL_MODE, fallback=True),
        busy_timeout_ms=config.getint(DATABASE_SECTION, DATABASE_BUSY_TIMEOUT_MS, fallback=30000),
        db_max_retries=config.getint(DATABASE_SECTION, DATABASE_DB_MAX_RETRIES, fallback=5),
        db_retry_delay=config.getfloat(DATABASE_SECTION, DATABASE_DB_RETRY_DELAY, fallback=0.3),
    )

    logger.info("  数据库路径: %s", database_config.database_path)
    logger.info("  数据库创建: %s", database_config.create_if_not_exists)
    logger.info("  数据库WAL模式: %s", database_config.use_wal_mode)
    logger.info("  数据库锁定等待超时: %s", database_config.busy_timeout_ms)
    logger.info("  数据库锁定等待重试次数: %s", database_config.db_max_retries)
    logger.info("  数据库锁定等待重试间隔: %s", database_config.db_retry_delay)

    try:
        initialize_database_and_table(database_config, table_creators, logger)
    except Exception as e:
        raise Exception(f"run_with_database: 数据库初始化失败: {e}") from e
