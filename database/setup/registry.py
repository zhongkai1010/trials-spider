"""数据库文件与 ``database/models`` 模块的映射。

``create_tables`` 根据当前 ``init_db`` 的数据库路径，仅创建对应模型文件中的表，
避免在 ``spider-ctr.db`` 等库中误建 CDE/region 等无关表。
"""

from __future__ import annotations

import importlib
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import cast

from loguru import logger
from sqlalchemy import Table
from sqlalchemy.orm import DeclarativeBase

from database.model import BaseModel

DB_BASENAME_TO_MODULES: dict[str, tuple[str, ...]] = {
    "spider-region.db": (
        "region_country_code",
        "region_dmfw_mca",
        "region_standard_flat",
        "region_xzqh_mca",
    ),
    "spider-ctr.db": (
        "ctr_trial",
        "ctr_trial_change",
        "ctr_trial_change_detail",
        "ctr_trial_detail",
        "ctr_trial_disease",
        "ctr_trial_ethic",
        "ctr_trial_institution",
        "ctr_trial_investigator",
    ),
    "spider-cfdi.db": (
        "cfdi_inspection",
        "cfdi_institution",
        "cfdi_institution_change",
        "cfdi_institution_fetch_log",
        "cfdi_investigator",
        "cfdi_specialty",
    ),
    "spider-cde.db": (
        "cde_accept",
        "cde_accept_review",
        "cde_breakthrough",
        "cde_chemical_drug",
        "cde_communication",
        "cde_conditional",
        "cde_default",
        "cde_market_drug",
        "cde_material_api",
        "cde_material_certificate",
        "cde_material_package",
        "cde_priority",
        "cde_problem",
        "cde_review_direct",
        "cde_review_new",
        "cde_review_supplement",
        "cde_timeline_accept",
        "cde_timeline_company",
    ),
    "spider-cde-trial.db": (
        "cde_trial",
        "cde_trial_change_log",
        "cde_trial_drug",
        "cde_trial_ethic",
        "cde_trial_institution",
        "cde_trial_institution_statistic",
        "cde_trial_investigator",
        "cde_trial_investigator_statistic",
        "cde_trial_sponsor",
        "cde_trial_sponsor_statistic",
    ),
    "trials-spider-institution.db": (
        "trials_institution",
        "trials_institution_project",
        "trials_institution_similarity",
    ),
    "trials-spider-drug.db": (
        "trials_drug",
        "trials_drug_name",
    ),
    "trials-spider-company.db": (
        "trials_company",
        "trials_company_event",
    ),
    "trials-spider-ethic-committee.db": (
        "trials_ethic_committee",
        "trials_ethic_committee_approval",
    ),
    "trials-spider-investigator.db": (
        "trials_investigator",
        "trials_investigator_project",
    ),
}

KNOWN_DB_BASENAMES: tuple[str, ...] = tuple[str, ...](DB_BASENAME_TO_MODULES.keys())


def resolve_modules_for_db_path(db_path: str) -> tuple[str, ...]:
    """根据数据库文件路径解析应建表的 models 子模块名。

    Args:
        db_path: SQLite 文件路径或 ``:memory:``。

    Returns:
        子模块名元组，如 ``("region_xzqh_mca",)``。

    Raises:
        ValueError: 路径无法映射到已知库时。
    """
    if not (db_path or "").strip():
        raise ValueError("db_path 不能为空")

    if db_path.strip() == ":memory:":
        raise ValueError("内存数据库 :memory: 无法自动推断模型模块，请对 create_tables(modules=[...]) 显式指定")

    basename = Path(db_path).name.lower()
    modules = DB_BASENAME_TO_MODULES.get(basename)
    if modules is not None:
        return modules

    raise ValueError(
        f"无法根据数据库文件 '{basename}' 推断 ORM 模型模块；已知库文件: {', '.join(KNOWN_DB_BASENAMES)}。请使用 create_tables(modules=('region_xzqh_mca',)) 等方式显式指定。"
    )


def _iter_model_classes(module_name: str) -> Iterable[type[DeclarativeBase]]:
    """加载 ``database.models.<module_name>`` 并枚举其中的 ORM 模型类。"""
    mod = importlib.import_module(f"database.models.{module_name}")
    for attr_name in dir(mod):
        if attr_name.startswith("_"):
            continue
        obj = getattr(mod, attr_name)
        if isinstance(obj, type) and issubclass(obj, BaseModel) and obj is not BaseModel and hasattr(obj, "__tablename__"):
            yield obj


def get_tables_for_modules(module_names: Sequence[str]) -> list[Table]:
    """收集若干 models 子模块中所有模型对应的 ``Table`` 对象。"""
    tables: list[Table] = []
    seen: set[str] = set()
    for module_name in module_names:
        for model_cls in _iter_model_classes(module_name):
            table = cast(Table, model_cls.__table__)
            if table.name in seen:
                continue
            seen.add(table.name)
            tables.append(table)
    return tables


def tables_for_db_path(
    db_path: str,
    *,
    modules: Sequence[str] | None = None,
) -> list[Table]:
    """解析数据库路径并返回应创建的表列表。

    Args:
        db_path: SQLite 路径。
        modules: 显式指定 models 子模块；为 None 时按 ``db_path`` 推断。

    Returns:
        待传入 ``metadata.create_all(tables=...)`` 的表列表。
    """
    module_names = tuple(modules) if modules is not None else resolve_modules_for_db_path(db_path)
    tables = get_tables_for_modules(module_names)
    if not tables:
        logger.warning("模块 {} 未解析到任何 ORM 表", module_names)
    return tables
