"""CDE 临床试验数据采集入口。

依次执行各 Worker，每个 Worker 继承 BaseWorker 并实现 execute()。
"""

import database.models  # noqa: F401 — 注册 ORM 表元数据
from common.runner import run_standard_pipeline
from workers import (
    ArchiveWorker,  # pyrefly: ignore
    CompareWorker,  # pyrefly: ignore
    DrugWorker,  # pyrefly: ignore
    ErratumWorker,  # pyrefly: ignore
    EthicsWorker,  # pyrefly: ignore
    InstitutionStatisticsWorker,  # pyrefly: ignore
    InstitutionWorker,  # pyrefly: ignore
    InvestigatorStatisticsWorker,  # pyrefly: ignore
    InvestigatorWorker,  # pyrefly: ignore
    ParserWorker,  # pyrefly: ignore
    ScraperWorker,  # pyrefly: ignore
    SponsorStatisticsWorker,  # pyrefly: ignore
    SponsorWorker,  # pyrefly: ignore
    UnregisterWorker,  # pyrefly: ignore
    UpdateWorker,  # pyrefly: ignore
)

_WORKER_CLASSES = [
    ScraperWorker,
    UpdateWorker,
    ErratumWorker,
    ParserWorker,
    InstitutionWorker,
    InvestigatorWorker,
    SponsorWorker,
    DrugWorker,
    EthicsWorker,
    ArchiveWorker,
    UnregisterWorker,
    CompareWorker,
    SponsorStatisticsWorker,
    InstitutionStatisticsWorker,
    InvestigatorStatisticsWorker,
]


def main() -> None:
    """CDE 临床试验数据采集入口函数。"""
    run_standard_pipeline(_WORKER_CLASSES, __file__)


if __name__ == "__main__":
    main()
