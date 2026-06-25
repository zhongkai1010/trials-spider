"""CFDI Workers 包.

目录按执行顺序命名 (``1_scraper`` ~ ``13_archive``), 通过此文件统一导出 Worker 类.
"""

from common.worker_registry import register_worker

_WORKER_DIRS = {
    "scraper": "1_scraper",
    "unregister": "2_unregister",
    "download": "3_download",
    "update": "4_update",
    "erratum": "5_erratum",
    "change": "6_change",
    "parser": "7_parser",
    "address": "8_address",
    "province": "9_province",
    "geocoder": "10_geocoder",
    "investigator": "11_investigator",
    "inspection": "12_inspection",
    "archive": "13_archive",
}

_WORKER_CLASSES = {
    "scraper": "ScraperWorker",
    "unregister": "UnregisterWorker",
    "download": "DownloadWorker",
    "update": "UpdateWorker",
    "erratum": "ErratumWorker",
    "change": "ChangeWorker",
    "parser": "ParserWorker",
    "address": "AddressWorker",
    "province": "ProvinceWorker",
    "geocoder": "GeocoderWorker",
    "investigator": "InvestigatorWorker",
    "inspection": "InspectionWorker",
    "archive": "ArchiveWorker",
}

ScraperWorker = register_worker("scraper", _WORKER_DIRS, _WORKER_CLASSES, __name__)
UnregisterWorker = register_worker("unregister", _WORKER_DIRS, _WORKER_CLASSES, __name__)
DownloadWorker = register_worker("download", _WORKER_DIRS, _WORKER_CLASSES, __name__)
UpdateWorker = register_worker("update", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ErratumWorker = register_worker("erratum", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ChangeWorker = register_worker("change", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ParserWorker = register_worker("parser", _WORKER_DIRS, _WORKER_CLASSES, __name__)
AddressWorker = register_worker("address", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ProvinceWorker = register_worker("province", _WORKER_DIRS, _WORKER_CLASSES, __name__)
GeocoderWorker = register_worker("geocoder", _WORKER_DIRS, _WORKER_CLASSES, __name__)
InvestigatorWorker = register_worker("investigator", _WORKER_DIRS, _WORKER_CLASSES, __name__)
InspectionWorker = register_worker("inspection", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ArchiveWorker = register_worker("archive", _WORKER_DIRS, _WORKER_CLASSES, __name__)

__all__ = [
    "ScraperWorker",
    "UnregisterWorker",
    "DownloadWorker",
    "UpdateWorker",
    "ErratumWorker",
    "ChangeWorker",
    "ParserWorker",
    "AddressWorker",
    "ProvinceWorker",
    "GeocoderWorker",
    "InvestigatorWorker",
    "InspectionWorker",
    "ArchiveWorker",
]
