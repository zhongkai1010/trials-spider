"""synchronize Workers 包。

按执行顺序编排：
1. syn_region — 区域数据
2. syn_cfdi — CFDI
3. syn_trials — trials-spider 核心
4. syn_cde_trial — CDE Trial
5. syn_chictr — ChiCTR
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

SynRegionWorker = import_module("workers.1_syn_region.run").SynRegionWorker
SynCFDIWorker = import_module("workers.2_syn_cfdi.run").SynCFDIWorker
SynTrialsWorker = import_module("workers.3_syn_trials.run").SynTrialsWorker
SynCDETrialWorker = import_module("workers.4_syn_cde_trial.run").SynCDETrialWorker
SynChictrWorker = import_module("workers.5_syn_chictr.run").SynChictrWorker

__all__ = [
    "SynRegionWorker",
    "SynCFDIWorker",
    "SynTrialsWorker",
    "SynCDETrialWorker",
    "SynChictrWorker",
]
