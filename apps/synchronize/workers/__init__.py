"""synchronize Workers 包。

目录按执行顺序命名，通过此文件保持统一导入路径：
1. syn_region — 区域数据
2. syn_cfdi — CFDI
3. syn_cde — CDE 受理
4. syn_cde_trial — CDE 临床试验
5. syn_chictr — ChiCTR
6. syn_institution — 机构数据
7. syn_investigator — 研究者数据
8. syn_ethic — 伦理委员会数据
9. syn_company — 企业标准数据
10. syn_drug — 药品标准数据
"""

from __future__ import annotations

import sys
from importlib import import_module
from pathlib import Path

_workers_dir = Path(__file__).resolve().parent
_sync_app = _workers_dir.parent
_repo_root = _sync_app.parents[1]
for _p in (_sync_app, _repo_root):
    _s = str(_p)
    if _s not in sys.path:
        sys.path.insert(0, _s)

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


def _get_worker(name: str):
    worker_dir = _WORKER_DIRS[name]
    class_name = _WORKER_CLASSES[name]
    module = import_module(f"workers.{worker_dir}.run")
    return getattr(module, class_name)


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
