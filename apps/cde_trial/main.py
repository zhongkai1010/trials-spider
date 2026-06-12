"""CDE 临床试验数据采集入口。

依次执行 13 个 Worker，每个 Worker 继承 BaseWorker 并实现 execute()。
"""

import database.models  # noqa: F401 — 注册 ORM 表元数据
from common.runner import run_standard_pipeline
from workers import (
    ArchiveWorker,
    CompareWorker,
    DrugWorker,
    ErratumWorker,
    EthicsWorker,
    InstitutionWorker,
    InvestigatorWorker,
    ParserWorker,
    ScraperWorker,
    SponsorWorker,
    StatisticsWorker,
    UnregisterWorker,
    UpdateWorker,
)

_WORKER_CLASSES = [
    ScraperWorker,
    UpdateWorker,
    ErratumWorker,
    CompareWorker,
    ParserWorker,
    InstitutionWorker,
    InvestigatorWorker,
    SponsorWorker,
    DrugWorker,
    EthicsWorker,
    StatisticsWorker,
    ArchiveWorker,
    UnregisterWorker,
]


def main() -> None:
    """CDE 临床试验数据采集入口函数。"""
    run_standard_pipeline(_WORKER_CLASSES, __file__)


if __name__ == "__main__":
    main()
