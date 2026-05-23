"""ChiCTR Workers 包。

目录按执行顺序命名（``1_scraper`` ~ ``12_status_check``），
通过此文件保持统一导入路径。
"""

import sys
from importlib import import_module

_WORKER_DIRS = {
    "scraper": "1_scraper",
    "download": "2_download",
    "parser": "3_parser",
    "institution": "4_institution",
    "investigator": "5_investigator",
    "ethics": "6_ethics",
    "disease": "7_disease",
    "archive": "8_archive",
    "change_scraper": "9_change_scraper",
    "change_download": "10_change_download",
    "change_parser": "11_change_parser",
    "status_check": "12_status_check",
}

_WORKER_CLASSES = {
    "scraper": "ScraperWorker",
    "download": "DownloadWorker",
    "parser": "ParserWorker",
    "institution": "InstitutionWorker",
    "investigator": "InvestigatorWorker",
    "ethics": "EthicsWorker",
    "disease": "DiseaseWorker",
    "archive": "ArchiveWorker",
    "change_scraper": "ChangeScraperWorker",
    "change_download": "ChangeDownloadWorker",
    "change_parser": "ChangeParserWorker",
    "status_check": "StatusCheckWorker",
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
DownloadWorker = _get_worker("download")
ParserWorker = _get_worker("parser")
InstitutionWorker = _get_worker("institution")
InvestigatorWorker = _get_worker("investigator")
EthicsWorker = _get_worker("ethics")
DiseaseWorker = _get_worker("disease")
ArchiveWorker = _get_worker("archive")
ChangeScraperWorker = _get_worker("change_scraper")
ChangeDownloadWorker = _get_worker("change_download")
ChangeParserWorker = _get_worker("change_parser")
StatusCheckWorker = _get_worker("status_check")

__all__ = [
    "ScraperWorker",
    "DownloadWorker",
    "ParserWorker",
    "InstitutionWorker",
    "InvestigatorWorker",
    "EthicsWorker",
    "DiseaseWorker",
    "ArchiveWorker",
    "ChangeScraperWorker",
    "ChangeDownloadWorker",
    "ChangeParserWorker",
    "StatusCheckWorker",
]
