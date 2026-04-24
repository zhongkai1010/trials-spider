"""trials_standard_institutions 表：investigator 机构名称规范化 worker 查询与平铺."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from common.database import SQLiteClient

_TABLE = "trials_standard_institutions"


def fetch_all_trials_standard_institutions(db: SQLiteClient) -> List[Dict[str, Any]]:
    """读取 trials_standard_institutions 全表数据（不做平铺）。

    Args:
        db: 主库 SQLite 客户端。

    Returns:
        行字典列表，字段含 name、clean_name、aliases、country、province、city、district、address。
    """
    rows = db.query(
        f"""
        SELECT
            name,
            clean_name,
            aliases,
            country,
            province,
            city,
            district,
            address
        FROM {_TABLE}
        """
    )
    return rows if rows else []


def _parse_aliases(aliases_raw: object) -> List[str]:
    """解析 aliases JSON 为去空白后的字符串列表。"""
    if aliases_raw is None:
        return []
    raw = str(aliases_raw).strip()
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, TypeError, ValueError):
        return []
    if not isinstance(parsed, list):
        return []
    out: List[str] = []
    for item in parsed:
        if not isinstance(item, str):
            continue
        s = item.strip()
        if s:
            out.append(s)
    return out


def find_sync_payload_for_institution_name(
    inst_rows: List[Dict[str, Any]],
    institution_name: str,
) -> Optional[Dict[str, Optional[str]]]:
    """在原始标准机构行中查找与 institution_name 完全相等的 name。

    Args:
        inst_rows: ``fetch_all_trials_standard_institutions`` 的查询结果。
        institution_name: trials_standard_investigators.institution_name（已 strip 亦可）。

    Returns:
        用于回写的字段：institution_clean_name（优先 clean_name 否则 name）、country、
        province、city、district、address；未匹配返回 None。
    """
    needle = (institution_name or "").strip()
    if not needle:
        return None
    for r in inst_rows or []:
        name = str(r.get("name") or "").strip()
        if needle == name:
            return _row_to_sync_payload(r)
    return None


def _row_to_sync_payload(r: Dict[str, Any]) -> Dict[str, Optional[str]]:
    """将标准机构一行转为同步用 payload。"""
    name = str(r.get("name") or "").strip()
    clean_name = str(r.get("clean_name") or "").strip()
    return {
        "institution_name": name or None,
        "institution_clean_name": clean_name or None,
        "country": str(r.get("country") or "").strip() or None,
        "province": str(r.get("province") or "").strip() or None,
        "city": str(r.get("city") or "").strip() or None,
        "district": str(r.get("district") or "").strip() or None,
        "address": str(r.get("address") or "").strip() or None,
    }


def flatten_standard_institutions_by_raw_clean_name(
    inst_rows: List[Dict[str, Any]],
) -> List[Dict[str, Optional[str]]]:
    """将原始标准机构行平铺为「raw_clean_name」列表。

    每条源记录：aliases 中每一项生成一行，name、clean_name、country、province、city、district、
    address 与原行相同，仅 raw_clean_name 不同。例如 aliases 为
    ``["嘉兴第二医院", "嘉兴市第二医院"]`` 则输出 2 条。

    若 aliases 为空或无法解析，则退化为单行：raw_clean_name 取 clean_name，否则取 name。

    Args:
        inst_rows: ``fetch_all_trials_standard_institutions`` 的查询结果。

    Returns:
        字典列表，每项含 name、clean_name、raw_clean_name、country、province、city、district、
        address（值均可为 None 或空字符串已规范为 Optional）。
    """
    out: List[Dict[str, Optional[str]]] = []
    for r in inst_rows or []:
        name = str(r.get("name") or "").strip() or None
        clean_name = str(r.get("clean_name") or "").strip() or None
        country = str(r.get("country") or "").strip() or None
        province = str(r.get("province") or "").strip() or None
        city = str(r.get("city") or "").strip() or None
        district = str(r.get("district") or "").strip() or None
        address = str(r.get("address") or "").strip() or None
        aliases = _parse_aliases(r.get("aliases"))
        if aliases:
            for raw in aliases:
                out.append(
                    {
                        "name": name,
                        "clean_name": clean_name,
                        "raw_clean_name": raw,
                        "country": country,
                        "province": province,
                        "city": city,
                        "district": district,
                        "address": address,
                    }
                )
            continue
        raw_fallback = (clean_name or name or "").strip()
        if not raw_fallback:
            continue
        out.append(
            {
                "name": name,
                "clean_name": clean_name,
                "raw_clean_name": raw_fallback,
                "country": country,
                "province": province,
                "city": city,
                "district": district,
                "address": address,
            }
        )
    return out
