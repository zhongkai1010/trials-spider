"""NMPA 国家药品监督管理局药品审评中心公开信息采集。

依次执行 18 个 Worker，每个 Worker 继承 BaseWorker 并实现 execute()。
"""

import sys
from pathlib import Path

from common.config import load_config, load_database_config
from common.constants import CONFIG_MAIN_NAME, CONFIG_MAIN_SECTION
from common.log import get_logger_from_config, load_log_config
from databse import create_tables, init_db
from workers import (
    AcceptReviewWorker,
    AcceptTimelineWorker,
    AcceptWorker,
    BreakthroughWorker,
    ChemicalDrugWorker,
    CompanyTimelineWorker,
    ConditionalWorker,
    ConsultationWorker,
    DefaultWorker,
    MarketWorker,
    MaterialApiWorker,
    MaterialCertificateWorker,
    MaterialPackageWorker,
    PriorityWorker,
    ProblemWorker,
    ReviewDirectWorker,
    ReviewNewWorker,
    ReviewSupplementWorker,
)

_WORKER_CLASSES = [
    AcceptWorker,
    AcceptReviewWorker,
    ReviewNewWorker,
    ReviewSupplementWorker,
    ReviewDirectWorker,
    ConsultationWorker,
    PriorityWorker,
    BreakthroughWorker,
    ProblemWorker,
    DefaultWorker,
    MarketWorker,
    MaterialApiWorker,
    MaterialCertificateWorker,
    MaterialPackageWorker,
    ChemicalDrugWorker,
    ConditionalWorker,
    AcceptTimelineWorker,
    CompanyTimelineWorker,
]


def main() -> None:
    config_path = Path(__file__).parent / "config.ini"
    config = load_config(config_path)

    db_cfg = load_database_config(config)
    init_db(db_cfg)
    create_tables()

    app_name = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback="app")
    log_config = load_log_config(config)
    logger = get_logger_from_config(config, "cde")

    logger.info("=" * 60)
    logger.info("%s 任务开始执行", app_name)
    logger.info("=" * 60)

    for worker_cls in _WORKER_CLASSES:
        section = worker_cls.SECTION
        name = config.get(section, "name", fallback=section)
        enabled = config.getboolean(section, "enabled", fallback=True)
        if not enabled:
            logger.info("  [%s] 已禁用，跳过", section)
            continue
        logger.info("-" * 60)
        logger.info("  开始执行: %s", name)
        worker_logger = get_logger_from_config(config, section)
        worker = worker_cls(config, worker_logger)
        result = worker.execute()
        ok = result.get("ok", False)
        inserted = result.get("inserted", 0)
        skipped = result.get("skipped", 0)
        total = result.get("total", 0)
        error = result.get("error", 0)
        logger.info(
            "  %s: %s — 新增 %d, 跳过 %d, 失败 %d",
            name,
            "成功" if ok else "部分失败",
            inserted,
            skipped,
            error,
        )
        if total > 0 and total != inserted + skipped + error:
            logger.info("    明细: 总 %d, 新增 %d, 跳过 %d, 错误 %d", total, inserted, skipped, error)
        logger.info("")

    logger.info("=" * 60)
    logger.info("%s 任务结束执行", app_name)
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n程序被用户中断\n")
        sys.exit(1)
