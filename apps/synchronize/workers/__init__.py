"""synchronize Workers 包。

目录按执行顺序编号，通过逻辑名对外导入，便于 ``main.py`` 引用。

执行顺序：
1. syn_region — 区域数据
2. syn_cfdi — CFDI
3. syn_trials — trials-spider 核心
4. syn_cde — CDE
5. syn_chictr — ChiCTR
"""

from __future__ import annotations

import sys
from importlib import import_module
from pathlib import Path

# 在导入子 worker（会拉 common）之前注入路径；支持 ``python -m workers.*.main``
_workers_dir = Path(__file__).resolve().parent
_sync_app = _workers_dir.parent
_repo_root = _sync_app.parents[1]
for _p in (_sync_app, _repo_root):
    _s = str(_p)
    if _s not in sys.path:
        sys.path.insert(0, _s)

_WORKER_MAP = {
    "syn_region": "1_syn_region",
    "syn_cfdi": "2_syn_cfdi",
    "syn_trials": "3_syn_trials",
    "syn_cde": "4_syn_cde",
    "syn_chictr": "5_syn_chictr",
}


def _import_worker(logical_name: str, numbered_dir: str):
    """导入 worker 模块并注册到 ``sys.modules``。"""
    workers_dir = Path(__file__).parent
    new_dir_path = workers_dir / numbered_dir

    if not new_dir_path.exists():
        raise ImportError(f"Worker 目录不存在: {logical_name} -> {numbered_dir}")

    try:
        new_module = import_module(f".{numbered_dir}", package="workers")
        sys.modules[f"workers.{logical_name}"] = new_module
        sys.modules[f"workers.{numbered_dir}"] = new_module
        return new_module, new_module.run
    except ImportError as e:
        raise ImportError(f"无法导入 worker: {logical_name} ({numbered_dir}) - {e}") from e


syn_region, syn_region_run = _import_worker("syn_region", _WORKER_MAP["syn_region"])
syn_cfdi, syn_cfdi_run = _import_worker("syn_cfdi", _WORKER_MAP["syn_cfdi"])
syn_trials, syn_trials_run = _import_worker("syn_trials", _WORKER_MAP["syn_trials"])
syn_cde, syn_cde_run = _import_worker("syn_cde", _WORKER_MAP["syn_cde"])
syn_chictr, syn_chictr_run = _import_worker("syn_chictr", _WORKER_MAP["syn_chictr"])

__all__ = [
    "syn_region",
    "syn_cfdi",
    "syn_trials",
    "syn_cde",
    "syn_chictr",
    "syn_region_run",
    "syn_cfdi_run",
    "syn_trials_run",
    "syn_cde_run",
    "syn_chictr_run",
]
