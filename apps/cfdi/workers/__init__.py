"""CFDI Workers 包.

目录按执行顺序命名 (``1_scraper`` ~ ``8_fetch_log_export``), 通过此文件统一导出 Worker 类.
"""

from common.worker_registry import register_worker

_WORKER_DIRS = {
    "scraper": "1_scraper",
    "unregister": "2_unregister",
    "specialty": "3_specialty",
    "investigator": "4_investigator",
    "inspection": "5_inspection",
    "institution_statistics": "6_institution_statistics",
    "specialty_statistics": "7_specialty_statistics",
    "fetch_log_export": "8_fetch_log_export",
}

_WORKER_CLASSES = {
    "scraper": "ScraperWorker",
    "unregister": "UnregisterWorker",
    "specialty": "SpecialtyWorker",
    "investigator": "InvestigatorWorker",
    "inspection": "InspectionWorker",
    "institution_statistics": "InstitutionStatisticsWorker",
    "specialty_statistics": "SpecialtyStatisticsWorker",
    "fetch_log_export": "FetchLogExportWorker",
}

ScraperWorker = register_worker("scraper", _WORKER_DIRS, _WORKER_CLASSES, __name__)
UnregisterWorker = register_worker("unregister", _WORKER_DIRS, _WORKER_CLASSES, __name__)
SpecialtyWorker = register_worker("specialty", _WORKER_DIRS, _WORKER_CLASSES, __name__)
InvestigatorWorker = register_worker("investigator", _WORKER_DIRS, _WORKER_CLASSES, __name__)
InspectionWorker = register_worker("inspection", _WORKER_DIRS, _WORKER_CLASSES, __name__)
InstitutionStatisticsWorker = register_worker("institution_statistics", _WORKER_DIRS, _WORKER_CLASSES, __name__)
SpecialtyStatisticsWorker = register_worker("specialty_statistics", _WORKER_DIRS, _WORKER_CLASSES, __name__)
FetchLogExportWorker = register_worker("fetch_log_export", _WORKER_DIRS, _WORKER_CLASSES, __name__)

__all__ = [
    "ScraperWorker",
    "UnregisterWorker",
    "SpecialtyWorker",
    "InvestigatorWorker",
    "InspectionWorker",
    "InstitutionStatisticsWorker",
    "SpecialtyStatisticsWorker",
    "FetchLogExportWorker",
]
