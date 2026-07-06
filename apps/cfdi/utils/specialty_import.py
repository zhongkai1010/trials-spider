"""CFDI 备案专业 JSON 解析与入库记录转换."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_specialty_rows(json_path: Path) -> list[dict[str, Any]]:
    """读取备案专业 JSON 原始行。

    Args:
        json_path: 专业 JSON 文件路径。

    Returns:
        过滤后的字典列表。

    Raises:
        ValueError: JSON 格式不是数组。
        OSError: 文件不存在或无法读取。
    """
    with json_path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, list):
        raise ValueError("CFDI 备案专业 JSON 格式异常，根节点必须为数组")
    return [row for row in data if isinstance(row, dict)]


def build_specialty_records(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """将原始 JSON 行转换为 ``cfdi_specialty`` 表记录。

    Args:
        rows: 原始 JSON 行列表。

    Returns:
        可直接写入专业表的记录列表。
    """
    records: list[dict[str, Any]] = []
    # 按 JSON 顺序生成 sort_order，保持与源文件一致
    for index, row in enumerate(rows, start=1):
        records.append(_build_specialty_record(row, index))
    return records


def _build_specialty_record(row: dict[str, Any], sort_order: int) -> dict[str, Any]:
    """将单条原始 JSON 行转换为专业表记录。

    Args:
        row: 原始 JSON 行。
        sort_order: 排序号。

    Returns:
        专业表字段字典。
    """
    level_raw = row.get("PLevel")
    level = level_raw if isinstance(level_raw, int) else int(str(level_raw or "0"))
    source_pk_id = str(row.get("pkid") or "") or None
    source_work_id = str(row.get("workId") or "") or None
    return {
        "specialty_code": str(row.get("id") or ""),
        "parent_specialty_code": str(row.get("pId") or "0"),
        "specialty_level": level,
        "specialty_name": str(row.get("name") or ""),
        "full_name": str(row.get("fulltext") or ""),
        "status_code": str(row.get("status") or "1"),
        "source_pk_id": source_pk_id,
        "source_work_id": source_work_id,
        "sort_order": sort_order,
        "institution_count": 0,
        "drug_institution_count": 0,
        "device_institution_count": 0,
        "investigator_count": 0,
        "drug_investigator_count": 0,
        "device_investigator_count": 0,
    }
