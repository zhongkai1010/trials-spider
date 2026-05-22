"""CDE Trials Workers 包

提供所有 workers 的统一导入接口。
"""

import sys
from importlib import import_module
from pathlib import Path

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
    "statistics": "10_statistics",
    "archive": "11_archive",
    "unregister": "12_unregister",
    "compare": "13_compare",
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
    "statistics": "StatisticsWorker",
    "archive": "ArchiveWorker",
    "unregister": "UnregisterWorker",
    "compare": "CompareWorker",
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
    "statistics": "StatisticsConfig",
    "archive": "ArchiveConfig",
    "unregister": "UnregisterConfig",
    "compare": "CompareConfig",
}


def _register_module_aliases() -> None:
    """注册短名子模块，供 ``python -m workers.update`` 等批处理脚本使用。"""
    pkg = __name__
    for alias, dir_name in _WORKER_DIRS.items():
        mod = import_module(f".{dir_name}", package=pkg)
        sys.modules[f"{pkg}.{alias}"] = mod
        sys.modules.setdefault(f"{pkg}.{dir_name}", mod)


def _get_worker(name: str):
    new_dir = _WORKER_DIRS[name]
    class_name = _WORKER_CLASSES[name]
    pkg = __name__
    module = import_module(f".{new_dir}", package=pkg)
    sys.modules[f"{pkg}.{name}"] = module
    sys.modules.setdefault(f"{pkg}.{new_dir}", module)
    return getattr(module, class_name)


def _get_config(name: str):
    new_dir = _WORKER_DIRS[name]
    class_name = _CONFIG_CLASSES[name]
    module = import_module(f".{new_dir}", package=__name__)
    return getattr(module, class_name)


_register_module_aliases()


ScraperWorker = _get_worker("scraper")
UpdateWorker = _get_worker("update")
ErratumWorker = _get_worker("erratum")
ParserWorker = _get_worker("parser")
InstitutionWorker = _get_worker("institution")
InvestigatorWorker = _get_worker("investigator")
SponsorWorker = _get_worker("sponsor")
DrugWorker = _get_worker("drug")
EthicsWorker = _get_worker("ethics")
StatisticsWorker = _get_worker("statistics")
ArchiveWorker = _get_worker("archive")
UnregisterWorker = _get_worker("unregister")
CompareWorker = _get_worker("compare")

ScraperConfig = _get_config("scraper")
UpdateConfig = _get_config("update")
ErratumConfig = _get_config("erratum")
ParserConfig = _get_config("parser")
InstitutionConfig = _get_config("institution")
InvestigatorConfig = _get_config("investigator")
SponsorConfig = _get_config("sponsor")
DrugConfig = _get_config("drug")
EthicsConfig = _get_config("ethics")
StatisticsConfig = _get_config("statistics")
ArchiveConfig = _get_config("archive")
UnregisterConfig = _get_config("unregister")
CompareConfig = _get_config("compare")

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
    "StatisticsWorker",
    "ArchiveWorker",
    "UnregisterWorker",
    "CompareWorker",
    "ScraperConfig",
    "UpdateConfig",
    "ErratumConfig",
    "ParserConfig",
    "InstitutionConfig",
    "InvestigatorConfig",
    "SponsorConfig",
    "DrugConfig",
    "EthicsConfig",
    "StatisticsConfig",
    "ArchiveConfig",
    "UnregisterConfig",
    "CompareConfig",
]
