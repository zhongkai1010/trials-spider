"""ChiCTR 临床试验数据采集入口。

依次执行 12 个 Worker，每个 Worker 继承 BaseWorker 并实现 execute()。
"""

import database.models  # noqa: F401 — 注册 ORM 表元数据
from common.runner import run_standard_pipeline
from workers import (
    ArchiveWorker,  # pyrefly: ignore
    ChangeDownloadWorker,  # pyrefly: ignore
    ChangeParserWorker,  # pyrefly: ignore
    ChangeScraperWorker,  # pyrefly: ignore
    DiseaseWorker,  # pyrefly: ignore
    DownloadWorker,  # pyrefly: ignore
    EthicsWorker,  # pyrefly: ignore
    InstitutionWorker,  # pyrefly: ignore
    InvestigatorWorker,  # pyrefly: ignore
    ParserWorker,  # pyrefly: ignore
    ScraperWorker,  # pyrefly: ignore
    StatusCheckWorker,  # pyrefly: ignore
)

_WORKER_CLASSES = [
    ScraperWorker,
    DownloadWorker,
    ParserWorker,
    InstitutionWorker,
    InvestigatorWorker,
    EthicsWorker,
    DiseaseWorker,
    ArchiveWorker,
    ChangeScraperWorker,
    ChangeDownloadWorker,
    ChangeParserWorker,
    StatusCheckWorker,
]

if __name__ == "__main__":
    run_standard_pipeline(_WORKER_CLASSES, __file__)
