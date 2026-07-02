"""实体维度试验统计的公共常量与纯函数。

供申办方、机构、研究者等维度统计 Worker 复用维度字段映射、文本标准化与计数递增逻辑。
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

CALC_VERSION = "1.0"
STAT_KEY_MAX_LENGTH = 191

DIMENSION_COUNT_FIELDS: tuple[str, ...] = (
    "trial_classification_be_ba_count",
    "trial_classification_safety_effectiveness_count",
    "trial_classification_pk_pd_count",
    "trial_classification_safety_count",
    "trial_classification_effectiveness_count",
    "trial_classification_other_count",
    "trial_phase_1_count",
    "trial_phase_2_count",
    "trial_phase_3_count",
    "trial_phase_4_count",
    "trial_phase_other_bioequivalence_trial_count",
    "trial_phase_other_unspecified_count",
    "trial_phase_other_bioequivalence_count",
    "trial_phase_other_be_count",
    "trial_phase_other_be_trial_count",
    "trial_phase_other_1_2_count",
    "trial_phase_other_count",
    "design_type_crossover_count",
    "design_type_parallel_count",
    "design_type_single_arm_count",
    "design_type_other_count",
    "trial_scope_domestic_count",
    "trial_scope_international_count",
    "trial_scope_unknown_count",
    "trial_scope_other_count",
    "trial_status_completed_count",
    "trial_status_running_count",
    "trial_status_terminated_count",
    "trial_status_paused_count",
    "trial_status_other_count",
)

_TRIAL_CLASSIFICATION_FIELD_MAP: dict[str, str] = {
    "生物等效性试验/生物利用度试验": "trial_classification_be_ba_count",
    "安全性和有效性": "trial_classification_safety_effectiveness_count",
    "药代动力学/药效动力学试验": "trial_classification_pk_pd_count",
    "安全性": "trial_classification_safety_count",
    "有效性": "trial_classification_effectiveness_count",
}

_TRIAL_PHASE_FIELD_MAP: dict[str, str] = {
    "I期": "trial_phase_1_count",
    "II期": "trial_phase_2_count",
    "III期": "trial_phase_3_count",
    "IV期": "trial_phase_4_count",
    "其它说明:生物等效性试验": "trial_phase_other_bioequivalence_trial_count",
    "其它说明为空": "trial_phase_other_unspecified_count",
    "其它说明:生物等效性": "trial_phase_other_bioequivalence_count",
    "其它说明:BE": "trial_phase_other_be_count",
    "其它说明:BE试验": "trial_phase_other_be_trial_count",
    "其它说明:I/II期": "trial_phase_other_1_2_count",
}

_DESIGN_TYPE_FIELD_MAP: dict[str, str] = {
    "交叉设计": "design_type_crossover_count",
    "平行分组": "design_type_parallel_count",
    "单臂试验": "design_type_single_arm_count",
}

_TRIAL_SCOPE_FIELD_MAP: dict[str, str] = {
    "国内试验": "trial_scope_domestic_count",
    "国际多中心试验": "trial_scope_international_count",
    "未填写": "trial_scope_unknown_count",
}

_TRIAL_STATUS_FIELD_MAP: dict[str, str] = {
    "已完成": "trial_status_completed_count",
    "进行中": "trial_status_running_count",
    "主动终止": "trial_status_terminated_count",
    "主动暂停": "trial_status_paused_count",
}


def empty_dimension_counts() -> dict[str, int]:
    """返回维度计数字段字典，初始值均为 0。"""
    return {name: 0 for name in DIMENSION_COUNT_FIELDS}


def normalize_dimension_text(value: Any) -> str:
    """标准化维度文本：合并空白，空值转为「未填写」。"""
    if value is None:
        return "未填写"
    text = str(value).replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text or "未填写"


def truncate_stat_key(value: str) -> str:
    """截断统计主体键至 191 字符，与 MySQL VARCHAR(191) 对齐。"""
    if len(value) <= STAT_KEY_MAX_LENGTH:
        return value
    return value[:STAT_KEY_MAX_LENGTH]


def parse_date_value(value: Any) -> date | None:
    """将明细中的日期字段解析为 ``date``。"""
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def resolve_entity_group_key(clean_name: Any, raw_name: Any) -> tuple[str, int]:
    """解析统计主体键与是否使用原始名称兜底。

    Args:
        clean_name: 清洗名称。
        raw_name: 原始名称。

    Returns:
        ``(统计主体键, 是否兜底)``；键为空表示跳过该行。
    """
    clean = normalize_dimension_text(clean_name)
    raw = normalize_dimension_text(raw_name)
    if clean != "未填写":
        return truncate_stat_key(clean), 0
    if raw != "未填写":
        return truncate_stat_key(raw), 1
    return "", 1


def increment_dimension_counts(counts: dict[str, int], row: dict[str, Any]) -> None:
    """根据单条明细递增各维度计数字段。"""
    counts[map_trial_classification_field(row.get("trial_classification"))] += 1
    counts[map_trial_phase_field(row.get("trial_phase_clean"), row.get("trial_phase"))] += 1
    counts[map_design_type_field(row.get("design_type"))] += 1
    counts[map_trial_scope_field(row.get("trial_scope"))] += 1
    counts[map_trial_status_field(row.get("trial_status"))] += 1


def map_trial_classification_field(value: Any) -> str:
    """将试验分类映射到固定统计字段名。"""
    normalized = normalize_dimension_text(value)
    mapped = _TRIAL_CLASSIFICATION_FIELD_MAP.get(normalized)
    if mapped:
        return mapped
    return "trial_classification_other_count"


def resolve_phase_value(trial_phase_clean: Any, trial_phase: Any) -> str:
    """解析试验分期统计值，优先清洗值并处理「其它说明」。"""
    raw = normalize_dimension_text(trial_phase_clean)
    if raw == "未填写":
        raw = normalize_dimension_text(trial_phase)
    if raw == "未填写":
        return raw
    for prefix in ("其他说明:", "其它说明:"):
        if prefix in raw:
            desc = raw.split(prefix, 1)[1].strip()
            return "其它说明为空" if not desc else f"其它说明:{desc}"
    if raw.startswith("其它") or raw.startswith("其他"):
        return "其它说明为空"
    return raw


def map_trial_phase_field(trial_phase_clean: Any, trial_phase: Any) -> str:
    """将试验分期映射到固定统计字段名。"""
    phase_value = resolve_phase_value(trial_phase_clean, trial_phase)
    return _TRIAL_PHASE_FIELD_MAP.get(phase_value, "trial_phase_other_count")


def map_design_type_field(value: Any) -> str:
    """将设计类型映射到固定统计字段名。"""
    normalized = normalize_dimension_text(value)
    return _DESIGN_TYPE_FIELD_MAP.get(normalized, "design_type_other_count")


def map_trial_scope_field(value: Any) -> str:
    """将试验范围映射到固定统计字段名。"""
    normalized = normalize_dimension_text(value)
    return _TRIAL_SCOPE_FIELD_MAP.get(normalized, "trial_scope_other_count")


def map_trial_status_field(value: Any) -> str:
    """将试验状态映射到固定统计字段名。"""
    normalized = normalize_dimension_text(value)
    return _TRIAL_STATUS_FIELD_MAP.get(normalized, "trial_status_other_count")
