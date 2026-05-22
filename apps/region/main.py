"""
地区数据采集

执行流程：依次创建各 Worker 实例并调用其 run() 方法。
1. country_code - 国家/区划代码
2. dmfw_mca - 采集区划信息（地名服务·民政）
3. xzqh_mca - 采集全国行政区划信息
4. classification - 行政区域数据归类
5. generate - 生成 address.json
"""

import os
import sys
from pathlib import Path
from typing import Any, Dict, Type

import databse.models  # noqa: F401 — 注册 ORM 表元数据
from apps.region.workers import (
    ClassificationWorker,
    CountryCodeWorker,
    DmfwMcaWorker,
    GenerateWorker,
    XzqhMcaWorker,
)
from common.base_worker import BaseWorker
from common.config import load_config
from common.constants import (
    CONFIG_MAIN_NAME,
    CONFIG_MAIN_SECTION,
    RESULT_ERROR,
    RESULT_INSERTED,
    RESULT_OK,
    RESULT_SKIPPED,
    RESULT_TOTAL,
    WORKER_ENABLED,
)
from common.database import load_database_config
from common.log import load_log_config, setup_logger_from_config
from databse.base import create_tables, init_db


def _run_worker(worker_cls: Type[BaseWorker], config, logger) -> Dict[str, Any]:
    """创建 Worker 实例并执行，处理 enabled 检查和日志输出。

    Args:
        worker_cls: Worker 类（须定义 ``SECTION`` 类属性）。
        config: 已加载的 ``ConfigParser`` 实例。
        logger: 应用级日志器。

    Returns:
        ``worker.execute()`` 的标准结果 dict（``ok`` / ``total`` / ``inserted`` /
        ``skipped`` / ``error``）；任务禁用时返回全零且 ``ok=True`` 的字典。
    """
    from common.config import get_config_worker_name

    section = worker_cls.SECTION
    name = get_config_worker_name(section, config)
    logger.info("=" * 60)
    enabled = config.getboolean(section, WORKER_ENABLED, fallback=False)

    if not enabled:
        logger.info(f"[{name}] 任务已禁用")
        logger.info("=" * 60)
        return {RESULT_OK: True, RESULT_TOTAL: 0, RESULT_INSERTED: 0, RESULT_SKIPPED: 0, RESULT_ERROR: 0}

    logger.info(f"[{name}] 任务已启用")
    logger.info("-" * 60)

    worker = worker_cls(config, logger)
    result = worker.execute()

    logger.info(
        f"{name}: 状态=%s, 总数=%d, 成功=%d, 跳过=%d, 失败=%d",
        "成功" if result.get(RESULT_OK, False) else "异常",
        result.get(RESULT_TOTAL, 0),
        result.get(RESULT_INSERTED, 0),
        result.get(RESULT_SKIPPED, 0),
        result.get(RESULT_ERROR, 0),
    )
    logger.info("=" * 60)
    logger.info("")
    logger.info("")
    logger.info("")
    return result


def main() -> None:
    """主函数：程序入口，依次执行各 Worker。

    从 ``config.ini`` 加载配置与日志；初始化数据库表结构后，
    按 country_code → dmfw_mca → xzqh_mca → classification → generate 顺序执行。
    各 Worker 的 ``enabled`` 开关由 ``_run_worker`` 读取；禁用任务仅记录日志后跳过。
    """
    # region 1. 加载配置与日志
    config_path = Path(__file__).parent / "config.ini"
    config = load_config(config_path)

    log_config = load_log_config(config)
    logger = setup_logger_from_config(log_config)
    app_name = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback="app")

    logger.info("=" * 60)
    logger.info(f"{app_name} 任务开始执行")
    logger.info("=" * 60)
    # endregion

    # region 2. 初始化数据库表结构
    logger.info("  初始化数据库表结构")
    db_cfg = load_database_config(config, logger)
    init_db(db_path=db_cfg.database_path)
    create_tables()
    logger.info("  数据库表结构初始化完成")
    # endregion

    workers: list[Type[BaseWorker]] = [
        CountryCodeWorker,
        DmfwMcaWorker,
        XzqhMcaWorker,
        ClassificationWorker,
        GenerateWorker,
    ]

    # region 3. 依次执行各 Worker
    for worker_cls in workers:
        _run_worker(worker_cls, config, logger)
    # endregion

    logger.info("=" * 60)
    logger.info(f"{app_name} 任务结束执行")
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n程序被用户中断\n")
        os._exit(1)
