"""CDE Trials Workers 包

提供所有 workers 的统一导入接口。
"""

from common.worker_registry import register_config, register_worker

_WORKER_DIRS = {
    "scraper": "1_scraper",
    "update": "2_update",
    "erratum": "3_erratum",
    "parser": "4_parser",
    "institution": "5_institution",
    "investigator": "6_investigator",
    "sponsor": "7_sponsor",
    "drug": "8_drug",
    "ethics": "9_ethics",
    "archive": "11_archive",
    "unregister": "12_unregister",
    "compare": "13_compare",
    "sponsor_statistics": "14_sponsor_statistics",
    "institution_statistics": "15_institution_statistics",
    "investigator_statistics": "16_investigator_statistics",
}

_WORKER_CLASSES = {
    "scraper": "ScraperWorker",
    "update": "UpdateWorker",
    "erratum": "ErratumWorker",
    "parser": "ParserWorker",
    "institution": "InstitutionWorker",
    "investigator": "InvestigatorWorker",
    "sponsor": "SponsorWorker",
    "drug": "DrugWorker",
    "ethics": "EthicsWorker",
    "archive": "ArchiveWorker",
    "unregister": "UnregisterWorker",
    "compare": "CompareWorker",
    "sponsor_statistics": "SponsorStatisticsWorker",
    "institution_statistics": "InstitutionStatisticsWorker",
    "investigator_statistics": "InvestigatorStatisticsWorker",
}

_CONFIG_CLASSES = {
    "scraper": "ScraperConfig",
    "update": "UpdateConfig",
    "erratum": "ErratumConfig",
    "parser": "ParserConfig",
    "institution": "InstitutionConfig",
    "investigator": "InvestigatorConfig",
    "sponsor": "SponsorConfig",
    "drug": "DrugConfig",
    "ethics": "EthicsConfig",
    "archive": "ArchiveConfig",
    "unregister": "UnregisterConfig",
    "compare": "CompareConfig",
    "sponsor_statistics": "SponsorStatisticsConfig",
    "institution_statistics": "InstitutionStatisticsConfig",
    "investigator_statistics": "InvestigatorStatisticsConfig",
}

ScraperWorker = register_worker("scraper", _WORKER_DIRS, _WORKER_CLASSES, __name__)
UpdateWorker = register_worker("update", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ErratumWorker = register_worker("erratum", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ParserWorker = register_worker("parser", _WORKER_DIRS, _WORKER_CLASSES, __name__)
InstitutionWorker = register_worker("institution", _WORKER_DIRS, _WORKER_CLASSES, __name__)
InvestigatorWorker = register_worker("investigator", _WORKER_DIRS, _WORKER_CLASSES, __name__)
SponsorWorker = register_worker("sponsor", _WORKER_DIRS, _WORKER_CLASSES, __name__)
DrugWorker = register_worker("drug", _WORKER_DIRS, _WORKER_CLASSES, __name__)
EthicsWorker = register_worker("ethics", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ArchiveWorker = register_worker("archive", _WORKER_DIRS, _WORKER_CLASSES, __name__)
UnregisterWorker = register_worker("unregister", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CompareWorker = register_worker("compare", _WORKER_DIRS, _WORKER_CLASSES, __name__)
SponsorStatisticsWorker = register_worker("sponsor_statistics", _WORKER_DIRS, _WORKER_CLASSES, __name__)
InstitutionStatisticsWorker = register_worker("institution_statistics", _WORKER_DIRS, _WORKER_CLASSES, __name__)
InvestigatorStatisticsWorker = register_worker("investigator_statistics", _WORKER_DIRS, _WORKER_CLASSES, __name__)

ScraperConfig = register_config("scraper", _WORKER_DIRS, _CONFIG_CLASSES, __name__)
UpdateConfig = register_config("update", _WORKER_DIRS, _CONFIG_CLASSES, __name__)
ErratumConfig = register_config("erratum", _WORKER_DIRS, _CONFIG_CLASSES, __name__)
ParserConfig = register_config("parser", _WORKER_DIRS, _CONFIG_CLASSES, __name__)
InstitutionConfig = register_config("institution", _WORKER_DIRS, _CONFIG_CLASSES, __name__)
InvestigatorConfig = register_config("investigator", _WORKER_DIRS, _CONFIG_CLASSES, __name__)
SponsorConfig = register_config("sponsor", _WORKER_DIRS, _CONFIG_CLASSES, __name__)
DrugConfig = register_config("drug", _WORKER_DIRS, _CONFIG_CLASSES, __name__)
EthicsConfig = register_config("ethics", _WORKER_DIRS, _CONFIG_CLASSES, __name__)
ArchiveConfig = register_config("archive", _WORKER_DIRS, _CONFIG_CLASSES, __name__)
UnregisterConfig = register_config("unregister", _WORKER_DIRS, _CONFIG_CLASSES, __name__)
CompareConfig = register_config("compare", _WORKER_DIRS, _CONFIG_CLASSES, __name__)
SponsorStatisticsConfig = register_config("sponsor_statistics", _WORKER_DIRS, _CONFIG_CLASSES, __name__)
InstitutionStatisticsConfig = register_config("institution_statistics", _WORKER_DIRS, _CONFIG_CLASSES, __name__)
InvestigatorStatisticsConfig = register_config("investigator_statistics", _WORKER_DIRS, _CONFIG_CLASSES, __name__)

__all__ = [
    "ScraperWorker",
    "UpdateWorker",
    "ErratumWorker",
    "ParserWorker",
    "InstitutionWorker",
    "InvestigatorWorker",
    "SponsorWorker",
    "DrugWorker",
    "EthicsWorker",
    "ArchiveWorker",
    "UnregisterWorker",
    "CompareWorker",
    "SponsorStatisticsWorker",
    "InstitutionStatisticsWorker",
    "InvestigatorStatisticsWorker",
    "ScraperConfig",
    "UpdateConfig",
    "ErratumConfig",
    "ParserConfig",
    "InstitutionConfig",
    "InvestigatorConfig",
    "SponsorConfig",
    "DrugConfig",
    "EthicsConfig",
    "ArchiveConfig",
    "UnregisterConfig",
    "CompareConfig",
    "SponsorStatisticsConfig",
    "InstitutionStatisticsConfig",
    "InvestigatorStatisticsConfig",
]
