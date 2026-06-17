"""NMPA CDE Workers 包。

目录按执行顺序命名（``1_accept`` ~ ``16_conditional``），
通过此文件保持统一导入路径。

每个 worker 导出其 Worker 类（通过 importlib 加载，避免数字目录名导致的语法问题）。
"""

import sys
from importlib import import_module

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
    "market": "11_market",
    "material_api": "12_material_api",
    "material_certificate": "13_material_certificate",
    "material_package": "14_material_package",
    "chemical_drug": "15_chemical_drug",
    "conditional": "16_conditional",
    "accept_timeline": "17_timeline_accept",
    "company_timeline": "18_timeline_company",
    "timeline_company_clean": "19_timeline_company_clean",
    "timeline_drug_clean": "20_timeline_drug_clean",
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
    "market": "MarketWorker",
    "material_api": "MaterialApiWorker",
    "material_certificate": "MaterialCertificateWorker",
    "material_package": "MaterialPackageWorker",
    "chemical_drug": "ChemicalDrugWorker",
    "conditional": "ConditionalWorker",
    "accept_timeline": "AcceptTimelineWorker",
    "company_timeline": "CompanyTimelineWorker",
    "timeline_company_clean": "TimelineCompanyCleanWorker",
    "timeline_drug_clean": "TimelineDrugCleanWorker",
}


def _get_worker(name: str):
    new_dir = _WORKER_DIRS[name]
    class_name = _WORKER_CLASSES[name]
    module = import_module(f".{new_dir}", package="apps.cde.workers")
    sys.modules[f"apps.cde.workers.{name}"] = module
    sys.modules[f"apps.cde.workers.{new_dir}"] = module
    return getattr(module, class_name)


AcceptWorker = _get_worker("accept")
AcceptReviewWorker = _get_worker("accept_review")
ReviewNewWorker = _get_worker("review_new")
ReviewSupplementWorker = _get_worker("review_supplement")
ReviewDirectWorker = _get_worker("review_direct")
ConsultationWorker = _get_worker("consultation")
PriorityWorker = _get_worker("priority")
BreakthroughWorker = _get_worker("breakthrough")
ProblemWorker = _get_worker("problem")
DefaultWorker = _get_worker("default")
MarketWorker = _get_worker("market")
MaterialApiWorker = _get_worker("material_api")
MaterialCertificateWorker = _get_worker("material_certificate")
MaterialPackageWorker = _get_worker("material_package")
ChemicalDrugWorker = _get_worker("chemical_drug")
ConditionalWorker = _get_worker("conditional")
AcceptTimelineWorker = _get_worker("accept_timeline")
CompanyTimelineWorker = _get_worker("company_timeline")
TimelineCompanyCleanWorker = _get_worker("timeline_company_clean")
TimelineDrugCleanWorker = _get_worker("timeline_drug_clean")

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
    "MarketWorker",
    "MaterialApiWorker",
    "MaterialCertificateWorker",
    "MaterialPackageWorker",
    "ChemicalDrugWorker",
    "ConditionalWorker",
    "AcceptTimelineWorker",
    "CompanyTimelineWorker",
    "TimelineCompanyCleanWorker",
    "TimelineDrugCleanWorker",
]
