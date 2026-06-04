"""CFDI 临床试验机构备案数据采集入口.

依次执行 13 个 Worker, 每个 Worker 继承 BaseWorker 并实现 execute().
"""

import database.models  # noqa: F401 — 注册 ORM 表元数据
from common.runner import run_standard_pipeline
from workers import (
    AddressWorker,
    ArchiveWorker,
    ChangeWorker,
    DownloadWorker,
    ErratumWorker,
    GeocoderWorker,
    InspectionWorker,
    InvestigatorWorker,
    ParserWorker,
    ProvinceWorker,
    ScraperWorker,
    UnregisterWorker,
    UpdateWorker,
)

_WORKER_CLASSES = [
    ScraperWorker,
    UnregisterWorker,
    DownloadWorker,
    UpdateWorker,
    ErratumWorker,
    ChangeWorker,
    ParserWorker,
    AddressWorker,
    ProvinceWorker,
    GeocoderWorker,
    InvestigatorWorker,
    InspectionWorker,
    ArchiveWorker,
]

if __name__ == "__main__":
    run_standard_pipeline(_WORKER_CLASSES, __file__)
