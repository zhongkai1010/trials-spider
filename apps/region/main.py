"""地区数据采集入口。

依次执行 5 个 Worker，每个 Worker 继承 BaseWorker 并实现 execute()。
"""

import database.models  # noqa: F401 — 注册 ORM 表元数据
from common.runner import run_standard_pipeline
from workers import (
    ClassificationWorker,  # pyrefly: ignore
    CountryCodeWorker,  # pyrefly: ignore
    DmfwMcaWorker,  # pyrefly: ignore
    GenerateWorker,  # pyrefly: ignore
    XzqhMcaWorker,  # pyrefly: ignore
)

_WORKER_CLASSES = [
    CountryCodeWorker,
    DmfwMcaWorker,
    XzqhMcaWorker,
    ClassificationWorker,
    GenerateWorker,
]

if __name__ == "__main__":
    run_standard_pipeline(_WORKER_CLASSES, __file__)
