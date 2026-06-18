"""NMPA 国家药品监督管理局药品审评中心公开信息采集。

依次执行 18 个 Worker，每个 Worker 继承 BaseWorker 并实现 execute()。
"""

import database.models  # noqa: F401 — 注册 ORM 表元数据
from common.runner import run_standard_pipeline
from workers import (
    AcceptReviewWorker,  # pyrefly: ignore
    AcceptTimelineWorker,  # pyrefly: ignore
    AcceptWorker,  # pyrefly: ignore
    BreakthroughWorker,  # pyrefly: ignore
    ChemicalDrugWorker,  # pyrefly: ignore
    CompanyTimelineWorker,  # pyrefly: ignore
    ConditionalWorker,  # pyrefly: ignore
    ConsultationWorker,  # pyrefly: ignore
    DefaultWorker,  # pyrefly: ignore
    MarketWorker,  # pyrefly: ignore
    MaterialApiWorker,  # pyrefly: ignore
    MaterialCertificateWorker,  # pyrefly: ignore
    MaterialPackageWorker,  # pyrefly: ignore
    PriorityWorker,  # pyrefly: ignore
    ProblemWorker,  # pyrefly: ignore
    ReviewDirectWorker,  # pyrefly: ignore
    ReviewNewWorker,  # pyrefly: ignore
    ReviewSupplementWorker,  # pyrefly: ignore
    TimelineCompanyCleanWorker,  # pyrefly: ignore
    TimelineDrugCleanWorker,  # pyrefly: ignore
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
    TimelineCompanyCleanWorker,
    TimelineDrugCleanWorker,
]

if __name__ == "__main__":
    run_standard_pipeline(_WORKER_CLASSES, __file__)
