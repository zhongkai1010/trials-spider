"""NMPA Workers 包。

提供所有 workers 的统一导入接口。
目录按执行顺序命名（1_accepted, 2_review 等），通过此文件保持逻辑名称导入路径不变。

执行顺序：
1. accepted - 受理品种目录抓取
2. review - 审评进度
3. publicity_new - 新报品种公示
4. publicity_supplement - 补充申请公示
5. publicity_direct - 直接审批公示
6. consultation - 沟通交流
7. priority - 优先审评
8. breakthrough - 突破性治疗
9. implicit - 临床试验默示许可
10. market - 上市药品
11. material_api - 原料药登记
12. material_excipient - 药用辅料登记
13. material_packaging - 药包材登记
14. drug - 药品目录
15. conditional - 附条件批准品种
"""

import sys
from importlib import import_module
from pathlib import Path
from types import ModuleType
from typing import Callable, Tuple


def _import_worker(old_name: str, new_dir: str) -> Tuple[ModuleType, Callable]:
    """导入 worker 模块，支持新旧目录名，并注册到 sys.modules。"""
    workers_dir = Path(__file__).parent
    new_dir_path = workers_dir / new_dir
    old_dir_path = workers_dir / old_name

    if new_dir_path.exists():
        try:
            new_module = import_module(f".{new_dir}", package="workers")
        except ImportError as e:
            raise ImportError(f"无法从新目录导入 worker: {old_name} ({new_dir}) - {e}") from e
        sys.modules[f"workers.{old_name}"] = new_module
        sys.modules[f"workers.{new_dir}"] = new_module
        return new_module, getattr(new_module, "run")

    if old_dir_path.exists():
        try:
            old_module = import_module(f".{old_name}", package="workers")
        except ImportError as e:
            raise ImportError(f"无法从旧目录导入 worker: {old_name} - {e}") from e
        return old_module, getattr(old_module, "run")

    raise ImportError(f"Worker 目录不存在: {old_name} 或 {new_dir}")


accepted, accepted_run = _import_worker("accepted", "1_accepted")
review, review_run = _import_worker("review", "2_review")
publicity_new, publicity_new_run = _import_worker("publicity_new", "3_publicity_new")
publicity_supplement, publicity_supplement_run = _import_worker("publicity_supplement", "4_publicity_supplement")
publicity_direct, publicity_direct_run = _import_worker("publicity_direct", "5_publicity_direct")
consultation, consultation_run = _import_worker("consultation", "6_consultation")
priority, priority_run = _import_worker("priority", "7_priority")
breakthrough, breakthrough_run = _import_worker("breakthrough", "8_breakthrough")
implicit, implicit_run = _import_worker("implicit", "9_implicit")
market, market_run = _import_worker("market", "10_market")
material_api, material_api_run = _import_worker("material_api", "11_material_api")
material_excipient, material_excipient_run = _import_worker("material_excipient", "12_material_excipient")
material_packaging, material_packaging_run = _import_worker("material_packaging", "13_material_packaging")
drug, drug_run = _import_worker("drug", "14_drug")
conditional, conditional_run = _import_worker("conditional", "15_conditional")

# 供 main.py 使用的 worker 列表：(config section, run 函数, 是否在日志间加空行)
WORKERS = [
    ("accepted", accepted_run, True),
    ("review", review_run, True),
    ("publicity_new", publicity_new_run, True),
    ("publicity_supplement", publicity_supplement_run, True),
    ("publicity_direct", publicity_direct_run, True),
    ("consultation", consultation_run, True),
    ("priority", priority_run, True),
    ("breakthrough", breakthrough_run, True),
    ("implicit", implicit_run, True),
    ("market", market_run, True),
    ("material_api", material_api_run, True),
    ("material_certificate", material_excipient_run, True),
    ("material_package", material_packaging_run, True),
    ("drug", drug_run, True),
    ("conditional", conditional_run, False),
]

__all__ = [
    "accepted",
    "review",
    "publicity_new",
    "publicity_supplement",
    "publicity_direct",
    "consultation",
    "priority",
    "breakthrough",
    "implicit",
    "accepted_run",
    "review_run",
    "publicity_new_run",
    "publicity_supplement_run",
    "publicity_direct_run",
    "consultation_run",
    "priority_run",
    "breakthrough_run",
    "implicit_run",
    "market",
    "material_api",
    "material_excipient",
    "material_packaging",
    "drug",
    "conditional",
    "market_run",
    "material_api_run",
    "material_excipient_run",
    "material_packaging_run",
    "drug_run",
    "conditional_run",
    "WORKERS",
]
