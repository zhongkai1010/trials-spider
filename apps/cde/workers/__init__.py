"""NMPA CDE Workers 包。

目录按执行顺序命名（``1_accept`` ~ ``16_conditional``），
通过此文件保持统一导入路径。

每个 worker 导出其 Worker 类（通过 importlib 加载，避免数字目录名导致的语法问题）。
"""

from common.worker_registry import register_worker

_WORKER_DIRS = {
    "accept": "1_accept",
    "accept_review": "2_accept_review",
    "review_new": "3_review_new",
    "review_supplement": "4_review_supplement",
    "review_direct": "5_review_direct",
    "consultation": "6_consultation",
    "priority": "7_priority",
    "breakthrough": "8_breakthrough",
    "problem": "9_problem",
    "default": "10_default",
    "market_drug": "11_market_drug",
    "material_api": "12_material_api",
    "material_certificate": "13_material_certificate",
    "material_package": "14_material_package",
    "chemical_drug": "15_chemical_drug",
    "conditional": "16_conditional",
    "accept_timeline": "17_timeline_accept",
    "company_timeline": "18_timeline_company",
}

_WORKER_CLASSES = {
    "accept": "AcceptWorker",
    "accept_review": "AcceptReviewWorker",
    "review_new": "ReviewNewWorker",
    "review_supplement": "ReviewSupplementWorker",
    "review_direct": "ReviewDirectWorker",
    "consultation": "ConsultationWorker",
    "priority": "PriorityWorker",
    "breakthrough": "BreakthroughWorker",
    "problem": "ProblemWorker",
    "default": "DefaultWorker",
    "market_drug": "MarketDrugWorker",
    "material_api": "MaterialApiWorker",
    "material_certificate": "MaterialCertificateWorker",
    "material_package": "MaterialPackageWorker",
    "chemical_drug": "ChemicalDrugWorker",
    "conditional": "ConditionalWorker",
    "accept_timeline": "AcceptTimelineWorker",
    "company_timeline": "CompanyTimelineWorker",
}


AcceptWorker = register_worker("accept", _WORKER_DIRS, _WORKER_CLASSES, __name__)
AcceptReviewWorker = register_worker("accept_review", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ReviewNewWorker = register_worker("review_new", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ReviewSupplementWorker = register_worker("review_supplement", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ReviewDirectWorker = register_worker("review_direct", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ConsultationWorker = register_worker("consultation", _WORKER_DIRS, _WORKER_CLASSES, __name__)
PriorityWorker = register_worker("priority", _WORKER_DIRS, _WORKER_CLASSES, __name__)
BreakthroughWorker = register_worker("breakthrough", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ProblemWorker = register_worker("problem", _WORKER_DIRS, _WORKER_CLASSES, __name__)
DefaultWorker = register_worker("default", _WORKER_DIRS, _WORKER_CLASSES, __name__)
MarketDrugWorker = register_worker("market_drug", _WORKER_DIRS, _WORKER_CLASSES, __name__)
MaterialApiWorker = register_worker("material_api", _WORKER_DIRS, _WORKER_CLASSES, __name__)
MaterialCertificateWorker = register_worker("material_certificate", _WORKER_DIRS, _WORKER_CLASSES, __name__)
MaterialPackageWorker = register_worker("material_package", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ChemicalDrugWorker = register_worker("chemical_drug", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ConditionalWorker = register_worker("conditional", _WORKER_DIRS, _WORKER_CLASSES, __name__)
AcceptTimelineWorker = register_worker("accept_timeline", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CompanyTimelineWorker = register_worker("company_timeline", _WORKER_DIRS, _WORKER_CLASSES, __name__)


__all__ = [
    "AcceptWorker",
    "AcceptReviewWorker",
    "ReviewNewWorker",
    "ReviewSupplementWorker",
    "ReviewDirectWorker",
    "ConsultationWorker",
    "PriorityWorker",
    "BreakthroughWorker",
    "ProblemWorker",
    "DefaultWorker",
    "MarketDrugWorker",
    "MaterialApiWorker",
    "MaterialCertificateWorker",
    "MaterialPackageWorker",
    "ChemicalDrugWorker",
    "ConditionalWorker",
    "AcceptTimelineWorker",
    "CompanyTimelineWorker",
]
