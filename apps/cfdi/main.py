"""CFDI 临床试验机构备案数据采集入口.

依次执行 8 个 Worker, 每个 Worker 继承 BaseWorker 并实现 execute().
"""

import database.models  # noqa: F401 — 注册 ORM 表元数据
from common.runner import run_standard_pipeline
from workers import (
    FetchLogExportWorker,  # pyrefly: ignore
    InspectionWorker,  # pyrefly: ignore
    InstitutionStatisticsWorker,  # pyrefly: ignore
    InvestigatorWorker,  # pyrefly: ignore
    ScraperWorker,  # pyrefly: ignore
    SpecialtyStatisticsWorker,  # pyrefly: ignore
    SpecialtyWorker,  # pyrefly: ignore
    UnregisterWorker,  # pyrefly: ignore
)

_WORKER_CLASSES = [
    ScraperWorker,
    UnregisterWorker,
    SpecialtyWorker,
    InvestigatorWorker,
    InspectionWorker,
    InstitutionStatisticsWorker,
    SpecialtyStatisticsWorker,
    FetchLogExportWorker,
]

if __name__ == "__main__":
    run_standard_pipeline(_WORKER_CLASSES, __file__)
