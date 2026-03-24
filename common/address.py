"""
地址解析工具模块

提供两类能力：
- 基于 cpca 的通用地址解析；
- 基于 region_standard_flat/address.json 的结构化解析与 JSON 读写。
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from common.address_types import RegionIndexes, RegionJson, RegionMeta, RegionNode


def _ensure_list(val: Any) -> List[str]:
    """将 search_keywords 字段统一转换为字符串列表。"""
    if not val:
        return []
    if isinstance(val, list):
        return [str(x) for x in val if x]
    if isinstance(val, str):
        try:
            data = json.loads(val)
            if isinstance(data, list):
                return [str(x) for x in data if x]
        except Exception:  # noqa: BLE001
            return [val]
    return [str(val)]


def build_region_json_structure(
    rows: List[Dict[str, Any]], total: int, logger: Optional[logging.Logger] = None
) -> RegionJson:
    """根据 region_standard_flat 原始行构建 RegionJson 结构（provinces + indexes）。"""
    if logger:
        logger.info("步骤3: 构建层级 JSON 结构")

    provinces_map: Dict[str, Dict[str, Any]] = {}
    cities_map: Dict[str, Dict[str, Any]] = {}

    province_names: Dict[str, str] = {}
    city_names: Dict[str, str] = {}
    district_names: Dict[str, str] = {}
    full_path_by_code: Dict[str, str] = {}
    parent_code: Dict[str, str] = {}

    def _build_node_key(row: Dict[str, Any]) -> str:
        """构建结点唯一键：仅使用 id。"""
        row_id = row.get("id")
        if row_id is None:
            return ""
        return str(row_id).strip()

    for row in rows:
        target_level = (row.get("target_level") or "").strip()
        node_key = _build_node_key(row)
        country_name = (row.get("country_name") or "").strip()
        province_name = (row.get("province_name") or "").strip()
        city_name = (row.get("city_name") or "").strip()
        district_name = (row.get("district_name") or "").strip()
        full_path = (row.get("full_path") or "").strip()
        postal_code = (row.get("postal_code") or "").strip()

        if target_level not in {"province", "city", "district"}:
            continue

        aliases = _ensure_list(row.get("search_keywords"))

        if node_key and full_path:
            full_path_by_code[node_key] = full_path

        if target_level == "province":
            if not node_key or not province_name:
                continue
            if node_key not in provinces_map:
                provinces_map[node_key] = {
                    "code": node_key,
                    "name": province_name,
                    "aliases": [],
                    "level": "province",
                    "full_path": full_path or f"{country_name}/{province_name}".strip("/"),
                    "children": [],
                }
            provinces_map[node_key]["aliases"] = sorted(
                list({*provinces_map[node_key].get("aliases", []), province_name, *aliases})
            )
            for name in [province_name, *aliases]:
                if name:
                    province_names[name] = node_key

        elif target_level == "city":
            if not node_key or not city_name:
                continue
            key = node_key
            if key not in cities_map:
                cities_map[key] = {
                    "code": node_key,
                    "name": city_name,
                    "aliases": [],
                    "level": "city",
                    "full_path": full_path or f"{country_name}/{province_name}/{city_name}".strip("/"),
                    "children": [],
                    "_province_name": province_name,
                }
            cities_map[key]["aliases"] = sorted(list({*cities_map[key].get("aliases", []), city_name, *aliases}))
            for name in [city_name, *aliases]:
                if name:
                    city_names[name] = node_key

        elif target_level == "district":
            if not node_key or not district_name:
                continue
            node: Dict[str, Any] = {
                "code": node_key,
                "name": district_name,
                "aliases": sorted(list({district_name, *aliases})),
                "level": "district",
                "full_path": full_path or f"{country_name}/{province_name}/{city_name}/{district_name}".strip("/"),
            }
            if postal_code:
                node["postal_code"] = postal_code
            city_key = f"{province_name}|{city_name}"
            bucket = cities_map.setdefault(city_key, {"_districts": []})
            bucket.setdefault("_districts", []).append(node)
            for name in [district_name, *aliases]:
                if name:
                    district_names[name] = node_key

    for _, city_node in list(cities_map.items()):
        if not isinstance(city_node.get("code"), str):
            continue
        city_code = city_node["code"]
        province_name = city_node.get("_province_name", "")

        parent_province_code = None
        for p_code, p_node in provinces_map.items():
            if p_node.get("name") == province_name or province_name in p_node.get("aliases", []):
                parent_province_code = p_code
                break
        if not parent_province_code:
            continue

        parent_node = provinces_map[parent_province_code]
        parent_node.setdefault("children", []).append(
            {
                "code": city_node["code"],
                "name": city_node["name"],
                "aliases": city_node.get("aliases", []),
                "level": "city",
                "full_path": city_node.get("full_path", ""),
                "children": [],
            }
        )
        parent_code[city_code] = parent_province_code

    for key, bucket in cities_map.items():
        if "_districts" not in bucket:
            continue
        try:
            _, city_name = key.split("|", 1)
        except ValueError:
            continue

        city_code = None
        for p_node in provinces_map.values():
            for c_node in p_node.get("children", []):
                if c_node.get("name") == city_name or city_name in c_node.get("aliases", []):
                    city_code = c_node["code"]
                    c_node.setdefault("children", []).extend(bucket["_districts"])
                    break
            if city_code:
                break

        if not city_code:
            continue

        for d in bucket["_districts"]:
            d_code = d.get("code")
            if d_code:
                parent_code[d_code] = city_code

    provinces = [
        RegionNode(
            code=p["code"],
            name=p["name"],
            aliases=p.get("aliases", []),
            level=p["level"],
            full_path=p.get("full_path", ""),
            children=[
                RegionNode(
                    code=c["code"],
                    name=c["name"],
                    aliases=c.get("aliases", []),
                    level=c["level"],
                    full_path=c.get("full_path", ""),
                    children=[
                        RegionNode(
                            code=d["code"],
                            name=d["name"],
                            aliases=d.get("aliases", []),
                            level=d["level"],
                            full_path=d.get("full_path", ""),
                            postal_code=d.get("postal_code"),
                        )
                        for d in c.get("children", [])
                    ],
                )
                for c in p.get("children", [])
            ],
        )
        for p in sorted(provinces_map.values(), key=lambda x: x.get("code", ""))
    ]

    meta = RegionMeta(version=1, generated_at="", total_rows=total)
    indexes = RegionIndexes(
        province_names=province_names,
        city_names=city_names,
        district_names=district_names,
        full_path_by_code=full_path_by_code,
        parent_code=parent_code,
    )

    return RegionJson(meta=meta, provinces=provinces, indexes=indexes)


def region_json_to_dict(data: RegionJson, generated_at: str) -> Dict[str, Any]:
    """将 RegionJson 转换为可写入 JSON 的 dict，并填充 generated_at。"""
    data.meta.generated_at = generated_at
    return asdict(data)


def load_region_json(path: str | Path) -> RegionJson:
    """从 address.json 读取并反序列化为 RegionJson。"""
    p = Path(path)
    raw = json.loads(p.read_text(encoding="utf-8"))

    meta_raw = raw.get("meta", {})
    indexes_raw = raw.get("indexes", {})

    meta = RegionMeta(
        version=int(meta_raw.get("version", 1)),
        generated_at=str(meta_raw.get("generated_at", "")),
        total_rows=int(meta_raw.get("total_rows", 0)),
    )

    def _build_node(node: Dict[str, Any]) -> RegionNode:
        return RegionNode(
            code=str(node.get("code", "")),
            name=str(node.get("name", "")),
            aliases=list(node.get("aliases", [])),
            level=str(node.get("level", "")),
            full_path=str(node.get("full_path", "")),
            postal_code=node.get("postal_code"),
            children=[_build_node(c) for c in node.get("children", [])],
        )

    provinces = [_build_node(n) for n in raw.get("provinces", [])]

    indexes = RegionIndexes(
        province_names=dict(indexes_raw.get("province_names", {})),
        city_names=dict(indexes_raw.get("city_names", {})),
        district_names=dict(indexes_raw.get("district_names", {})),
        full_path_by_code=dict(indexes_raw.get("full_path_by_code", {})),
        parent_code=dict(indexes_raw.get("parent_code", {})),
    )

    return RegionJson(meta=meta, provinces=provinces, indexes=indexes)


def find_best_match(text: str, mapping: Dict[str, str]) -> Optional[str]:
    """返回最长匹配中的单个 code。"""
    from common.address_region import _find_best_matches

    codes = _find_best_matches(text, mapping)
    if not codes:
        return None
    return sorted(codes)[0]

