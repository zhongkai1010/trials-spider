"""CFDI 备案专业 JSON 解析与入库记录转换."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def parse_specialty_prof_infos(data: Any) -> list[dict[str, Any]]:
    """从接口或文件 JSON 中解析 ``profInfos`` 专业行。

    Args:
        data: 根节点为数组，或含 ``profInfos`` 数组的对象。

    Returns:
        过滤后的专业字典列表。

    Raises:
        ValueError: JSON 结构无法解析出专业列表。
    """
    if isinstance(data, list):  # 兼容旧版 specialty.json 根节点数组
        return [row for row in data if isinstance(row, dict)]
    if isinstance(data, dict):  # 接口 PUB010100.do 返回含 profInfos 的对象
        raw = data.get("profInfos")
        if isinstance(raw, list):
            return [row for row in raw if isinstance(row, dict)]
    raise ValueError("CFDI 备案专业 JSON 格式异常，根节点须为数组或含 profInfos 数组")


def parse_specialty_rows_from_text(text: str) -> list[dict[str, Any]]:
    """解析 JSON 文本并提取专业原始行。

    Args:
        text: JSON 字符串。

    Returns:
        专业原始行列表。
    """
    data = json.loads(text)  # 解析接口或文件 JSON 文本
    return parse_specialty_prof_infos(data)  # 提取 profInfos 专业行


def load_specialty_rows(json_path: Path) -> list[dict[str, Any]]:
    """读取备案专业 JSON 文件并提取原始行。

    Args:
        json_path: 专业 JSON 文件路径。

    Returns:
        过滤后的字典列表。

    Raises:
        ValueError: JSON 格式无法解析。
        OSError: 文件不存在或无法读取。
    """
    with json_path.open("r", encoding="utf-8") as file:
        data = json.load(file)  # 读取本地 JSON 回退文件
    return parse_specialty_prof_infos(data)  # 提取 profInfos 或根数组


def build_specialty_records(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """将原始 JSON 行转换为 ``cfdi_specialty`` 表记录。

    Args:
        rows: 原始 JSON 行列表。

    Returns:
        可直接写入专业表的记录列表。
    """
    records: list[dict[str, Any]] = []
    for index, row in enumerate(rows, start=1):  # 按源顺序生成 sort_order
        records.append(_build_specialty_record(row, index))  # 映射为 cfdi_specialty 字段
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
