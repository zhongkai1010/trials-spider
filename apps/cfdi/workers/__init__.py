"""CFDI Workers 包.

目录按执行顺序命名 (``1_scraper`` ~ ``6_specialty_statistics``), 通过此文件统一导出 Worker 类.
"""

from common.worker_registry import register_worker

_WORKER_DIRS = {
    "scraper": "1_scraper",
    "unregister": "2_unregister",
    "investigator": "3_investigator",
    "inspection": "4_inspection",
    "institution_statistics": "5_institution_statistics",
    "specialty_statistics": "6_specialty_statistics",
}

_WORKER_CLASSES = {
    "scraper": "ScraperWorker",
    "unregister": "UnregisterWorker",
    "investigator": "InvestigatorWorker",
    "inspection": "InspectionWorker",
    "institution_statistics": "InstitutionStatisticsWorker",
    "specialty_statistics": "SpecialtyStatisticsWorker",
}

ScraperWorker = register_worker("scraper", _WORKER_DIRS, _WORKER_CLASSES, __name__)
UnregisterWorker = register_worker("unregister", _WORKER_DIRS, _WORKER_CLASSES, __name__)
InvestigatorWorker = register_worker("investigator", _WORKER_DIRS, _WORKER_CLASSES, __name__)
InspectionWorker = register_worker("inspection", _WORKER_DIRS, _WORKER_CLASSES, __name__)
InstitutionStatisticsWorker = register_worker("institution_statistics", _WORKER_DIRS, _WORKER_CLASSES, __name__)
SpecialtyStatisticsWorker = register_worker("specialty_statistics", _WORKER_DIRS, _WORKER_CLASSES, __name__)

__all__ = [
    "ScraperWorker",
    "UnregisterWorker",
    "InvestigatorWorker",
    "InspectionWorker",
    "InstitutionStatisticsWorker",
    "SpecialtyStatisticsWorker",
]
