"""ChiCTR Workers 包。

目录按执行顺序命名（``1_scraper`` ~ ``12_status_check``），
通过此文件保持统一导入路径。
"""

from common.worker_registry import register_worker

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


ScraperWorker = register_worker("scraper", _WORKER_DIRS, _WORKER_CLASSES, __name__)
DownloadWorker = register_worker("download", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ParserWorker = register_worker("parser", _WORKER_DIRS, _WORKER_CLASSES, __name__)
InstitutionWorker = register_worker("institution", _WORKER_DIRS, _WORKER_CLASSES, __name__)
InvestigatorWorker = register_worker("investigator", _WORKER_DIRS, _WORKER_CLASSES, __name__)
EthicsWorker = register_worker("ethics", _WORKER_DIRS, _WORKER_CLASSES, __name__)
DiseaseWorker = register_worker("disease", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ArchiveWorker = register_worker("archive", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ChangeScraperWorker = register_worker("change_scraper", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ChangeDownloadWorker = register_worker("change_download", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ChangeParserWorker = register_worker("change_parser", _WORKER_DIRS, _WORKER_CLASSES, __name__)
StatusCheckWorker = register_worker("status_check", _WORKER_DIRS, _WORKER_CLASSES, __name__)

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
