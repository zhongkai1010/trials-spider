"""NMPA 国家药品监督管理局药品审评中心公开信息采集。

依次执行 18 个 Worker，每个 Worker 继承 BaseWorker 并实现 execute()。
"""

import database.models  # noqa: F401 — 注册 ORM 表元数据
from common.runner import run_standard_pipeline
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
    TimelineCompanyCleanWorker,
    TimelineDrugCleanWorker,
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
