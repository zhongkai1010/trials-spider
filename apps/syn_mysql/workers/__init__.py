"""syn_mysql Workers 包。

目录按执行顺序命名，通过此文件保持统一导入路径。
"""

from __future__ import annotations

from importlib import import_module
from typing import Any

_WORKER_DIRS = {
    "syn_region": "1_syn_region",
    "syn_cfdi": "2_syn_cfdi",
    "syn_cde": "3_syn_cde",
    "syn_cde_trial": "4_syn_cde_trial",
    "syn_chictr": "5_syn_chictr",
    "syn_institution": "6_syn_institution",
    "syn_investigator": "7_syn_investigator",
    "syn_ethic": "8_syn_ethic",
    "syn_company": "9_syn_company",
    "syn_drug": "10_syn_drug",
}

_WORKER_CLASSES = {
    "syn_region": "SynRegionWorker",
    "syn_cfdi": "SynCFDIWorker",
    "syn_cde": "SynCDEWorker",
    "syn_cde_trial": "SynCDETrialWorker",
    "syn_chictr": "SynChictrWorker",
    "syn_institution": "SynInstitutionWorker",
    "syn_investigator": "SynInvestigatorWorker",
    "syn_ethic": "SynEthicWorker",
    "syn_company": "SynCompanyWorker",
    "syn_drug": "SynDrugWorker",
}


def _get_worker(name: str) -> Any:
    """按 worker 名称加载对应 Worker 类。"""
    worker_dir = _WORKER_DIRS[name]
    class_name = _WORKER_CLASSES[name]
    module = import_module(f".{worker_dir}.run", package=__name__)
    return getattr(module, class_name)


def get_worker_classes() -> list[tuple[Any, str]]:
    """按执行顺序返回 Worker 类与配置节名。"""
    return [
        (_get_worker("syn_region"), "syn_region"),
        (_get_worker("syn_cfdi"), "syn_cfdi"),
        (_get_worker("syn_cde"), "syn_cde"),
        (_get_worker("syn_cde_trial"), "syn_cde_trial"),
        (_get_worker("syn_chictr"), "syn_chictr"),
        (_get_worker("syn_institution"), "syn_institution"),
        (_get_worker("syn_investigator"), "syn_investigator"),
        (_get_worker("syn_ethic"), "syn_ethic"),
        (_get_worker("syn_company"), "syn_company"),
        (_get_worker("syn_drug"), "syn_drug"),
    ]


SynRegionWorker = _get_worker("syn_region")
SynCFDIWorker = _get_worker("syn_cfdi")
SynCDEWorker = _get_worker("syn_cde")
SynCDETrialWorker = _get_worker("syn_cde_trial")
SynChictrWorker = _get_worker("syn_chictr")
SynInstitutionWorker = _get_worker("syn_institution")
SynInvestigatorWorker = _get_worker("syn_investigator")
SynEthicWorker = _get_worker("syn_ethic")
SynCompanyWorker = _get_worker("syn_company")
SynDrugWorker = _get_worker("syn_drug")

__all__ = [
    "get_worker_classes",
    "SynRegionWorker",
    "SynCFDIWorker",
    "SynCDEWorker",
    "SynCDETrialWorker",
    "SynChictrWorker",
    "SynInstitutionWorker",
    "SynInvestigatorWorker",
    "SynEthicWorker",
    "SynCompanyWorker",
    "SynDrugWorker",
]
