"""CFDI Workers 包.

目录按执行顺序命名 (``1_scraper`` ~ ``13_archive``), 通过此文件统一导出 Worker 类.
"""

import sys
from importlib import import_module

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


def _get_worker(name: str):
    new_dir = _WORKER_DIRS[name]
    class_name = _WORKER_CLASSES[name]
    pkg = __name__
    module = import_module(f".{new_dir}", package=pkg)
    sys.modules[f"{pkg}.{name}"] = module
    sys.modules[f"{pkg}.{new_dir}"] = module
    return getattr(module, class_name)


ScraperWorker = _get_worker("scraper")
UnregisterWorker = _get_worker("unregister")
DownloadWorker = _get_worker("download")
UpdateWorker = _get_worker("update")
ErratumWorker = _get_worker("erratum")
ChangeWorker = _get_worker("change")
ParserWorker = _get_worker("parser")
AddressWorker = _get_worker("address")
ProvinceWorker = _get_worker("province")
GeocoderWorker = _get_worker("geocoder")
InvestigatorWorker = _get_worker("investigator")
InspectionWorker = _get_worker("inspection")
ArchiveWorker = _get_worker("archive")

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
