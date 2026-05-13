"""NMPA Workers 包。

提供所有 workers 的统一导入接口。
物理目录按执行顺序命名（如 ``1_accept``、``2_accept_review``）；配置节名为 ``accept``、
``accept_review``、``chemical_drug`` 等（见 ``config.ini``）。本模块以配置节名注册 ``sys.modules``，并保留
旧逻辑名（``accepted``、``review`` 等）别名。

执行顺序（``WORKERS`` 中配置节名 / 兼容导入名）：
1. accept / accepted - 受理品种目录抓取
2. accept_review / review - 审评进度
3. review_new / publicity_new - 新报品种公示
4. review_supplement / publicity_supplement - 补充申请公示
5. review_direct / publicity_direct - 直接审批公示
6. consultation - 沟通交流
7. priority - 优先审评
8. breakthrough - 突破性治疗
9. problem - 共性问题公示
10. implicit - 临床试验默示许可（目录 ``10_default`` 或 ``9_implicit``）
11. market - 上市药品
12. material_api - 原料药登记
13. material_certificate / material_excipient - 药用辅料登记（目录 ``13_material_certificate``）
14. material_package / material_packaging - 药包材登记（目录 ``14_material_package``）
15. chemical_drug / drug - 中国上市化学药品目录（目录 ``15_chemical_drug``，表 ``cde_chemical_drug``）
16. conditional - 附条件批准品种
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


def _import_worker_first(logical_name: str, *dir_names: str) -> Tuple[ModuleType, Callable]:
    """按候选目录顺序导入第一个存在的 worker 包。"""
    workers_dir = Path(__file__).parent
    for d in dir_names:
        if (workers_dir / d).exists():
            return _import_worker(logical_name, d)
    raise ImportError(f"Worker 目录不存在: {logical_name}，候选: {', '.join(dir_names)}")


# region 与 config.ini 节名一致的主注册 + 旧逻辑名别名

accept, accept_run = _import_worker_first("accept", "1_accept", "1_accepted")
sys.modules["workers.accepted"] = accept
accepted, accepted_run = accept, accept_run

accept_review, accept_review_run = _import_worker_first(
    "accept_review", "2_accept_review", "2_review"
)
sys.modules["workers.review"] = accept_review
review, review_run = accept_review, accept_review_run

review_new, review_new_run = _import_worker_first(
    "review_new", "3_review_new", "3_publicity_new"
)
sys.modules["workers.publicity_new"] = review_new
publicity_new, publicity_new_run = review_new, review_new_run

review_supplement, review_supplement_run = _import_worker_first(
    "review_supplement", "4_review_supplement", "4_publicity_supplement"
)
sys.modules["workers.publicity_supplement"] = review_supplement
publicity_supplement, publicity_supplement_run = review_supplement, review_supplement_run

review_direct, review_direct_run = _import_worker_first(
    "review_direct", "5_review_direct", "5_publicity_direct"
)
sys.modules["workers.publicity_direct"] = review_direct
publicity_direct, publicity_direct_run = review_direct, review_direct_run

# endregion

consultation, consultation_run = _import_worker("consultation", "6_consultation")
priority, priority_run = _import_worker("priority", "7_priority")
breakthrough, breakthrough_run = _import_worker("breakthrough", "8_breakthrough")
problem, problem_run = _import_worker("problem", "9_problem")
implicit, implicit_run = _import_worker_first("implicit", "10_default", "9_implicit", "16_implicit")
market, market_run = _import_worker_first("market", "11_market", "10_market")
material_api, material_api_run = _import_worker_first(
    "material_api", "12_material_api", "11_material_api"
)
material_certificate, material_certificate_run = _import_worker_first(
    "material_certificate",
    "13_material_certificate",
    "13_material_excipient",
    "12_material_excipient",
)
sys.modules["workers.material_excipient"] = material_certificate
material_excipient, material_excipient_run = material_certificate, material_certificate_run

material_package, material_package_run = _import_worker_first(
    "material_package",
    "14_material_package",
    "14_material_packaging",
    "13_material_packaging",
)
sys.modules["workers.material_packaging"] = material_package
material_packaging, material_packaging_run = material_package, material_package_run
chemical_drug, chemical_drug_run = _import_worker_first(
    "chemical_drug", "15_chemical_drug", "15_drug", "14_drug"
)
sys.modules["workers.drug"] = chemical_drug
drug, drug_run = chemical_drug, chemical_drug_run
conditional, conditional_run = _import_worker("conditional", "16_conditional")

# 供 main.py 使用的 worker 列表：(config section, run 函数, 是否在日志间加空行)
WORKERS = [
    ("accept", accept_run, True),
    ("accept_review", accept_review_run, True),
    ("review_new", review_new_run, True),
    ("review_supplement", review_supplement_run, True),
    ("review_direct", review_direct_run, True),
    ("consultation", consultation_run, True),
    ("priority", priority_run, True),
    ("breakthrough", breakthrough_run, True),
    ("problem", problem_run, True),
    ("implicit", implicit_run, True),
    ("market", market_run, True),
    ("material_api", material_api_run, True),
    ("material_certificate", material_certificate_run, True),
    ("material_package", material_package_run, True),
    ("chemical_drug", chemical_drug_run, True),
    ("conditional", conditional_run, False),
]

__all__ = [
    "accept",
    "accept_run",
    "accept_review",
    "accept_review_run",
    "review_new",
    "review_new_run",
    "review_supplement",
    "review_supplement_run",
    "review_direct",
    "review_direct_run",
    "accepted",
    "review",
    "publicity_new",
    "publicity_supplement",
    "publicity_direct",
    "accepted_run",
    "review_run",
    "publicity_new_run",
    "publicity_supplement_run",
    "publicity_direct_run",
    "consultation",
    "priority",
    "breakthrough",
    "problem",
    "implicit",
    "consultation_run",
    "priority_run",
    "breakthrough_run",
    "problem_run",
    "implicit_run",
    "market",
    "material_api",
    "material_certificate",
    "material_package",
    "material_excipient",
    "material_packaging",
    "chemical_drug",
    "drug",
    "conditional",
    "market_run",
    "material_api_run",
    "material_certificate_run",
    "material_package_run",
    "material_excipient_run",
    "material_packaging_run",
    "chemical_drug_run",
    "drug_run",
    "conditional_run",
    "WORKERS",
]
