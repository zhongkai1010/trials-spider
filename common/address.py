"""
地址解析工具模块

提供两类能力：
- 基于 cpca 的通用地址解析；
- 基于 region_standard_flat/address.json 的结构化解析与 JSON 读写。
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class RegionMeta:
    """address.json 顶层 meta 信息。"""

    version: int
    generated_at: str
    total_rows: int


@dataclass
class RegionNode:
    """省/市/区 结点。用于 `provinces` 树结构。"""

    code: str
    name: str
    aliases: List[str]
    level: str
    full_path: str
    children: List["RegionNode"] = field(default_factory=list)
    postal_code: Optional[str] = None


@dataclass
class RegionIndexes:
    """address.json 中的各类索引结构，便于文本解析和反查。"""

    province_names: Dict[str, str]
    city_names: Dict[str, str]
    district_names: Dict[str, str]
    full_path_by_code: Dict[str, str]
    parent_code: Dict[str, str]


@dataclass
class RegionJson:
    """address.json 整体结构对应的 dataclass。"""

    meta: RegionMeta
    provinces: List[RegionNode]
    indexes: RegionIndexes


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

    for row in rows:
        target_level = (row.get("target_level") or "").strip()
        ad_code = (row.get("ad_code") or "").strip()
        country_name = (row.get("country_name") or "").strip()
        province_name = (row.get("province_name") or "").strip()
        city_name = (row.get("city_name") or "").strip()
        district_name = (row.get("district_name") or "").strip()
        full_path = (row.get("full_path") or "").strip()
        postal_code = (row.get("postal_code") or "").strip()

        if target_level not in {"province", "city", "district"}:
            continue

        aliases = _ensure_list(row.get("search_keywords"))

        if ad_code and full_path:
            full_path_by_code[ad_code] = full_path

        if target_level == "province":
            if not ad_code or not province_name:
                continue
            if ad_code not in provinces_map:
                provinces_map[ad_code] = {
                    "code": ad_code,
                    "name": province_name,
                    "aliases": [],
                    "level": "province",
                    "full_path": full_path or f"{country_name}/{province_name}".strip("/"),
                    "children": [],
                }
            provinces_map[ad_code]["aliases"] = sorted(
                list({*provinces_map[ad_code].get("aliases", []), province_name, *aliases})
            )
            for name in [province_name, *aliases]:
                if name:
                    province_names[name] = ad_code

        elif target_level == "city":
            if not ad_code or not city_name:
                continue
            key = ad_code
            if key not in cities_map:
                cities_map[key] = {
                    "code": ad_code,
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
                    city_names[name] = ad_code

        elif target_level == "district":
            if not ad_code or not district_name:
                continue
            node: Dict[str, Any] = {
                "code": ad_code,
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
                    district_names[name] = ad_code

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


def _find_best_match(text: str, mapping: Dict[str, str]) -> Optional[str]:
    """在文本中查找映射表中最长匹配的名称，返回对应 code。"""
    best_code: Optional[str] = None
    best_len = 0
    for name, code in mapping.items():
        if not name:
            continue
        if name in text and len(name) > best_len:
            best_len = len(name)
            best_code = code
    return best_code


def parse_address_with_region_json(
    address: str, data: RegionJson
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """使用 address.json 的索引解析地址文本，返回 (省名, 市名, 区名)。"""
    if not address or not address.strip():
        return None, None, None

    text = address.strip()
    idx = data.indexes

    # 优先匹配区县，其次城市，最后省份
    district_code = _find_best_match(text, idx.district_names)
    city_code = None
    province_code = None

    if district_code:
        city_code = idx.parent_code.get(district_code)
        if city_code:
            province_code = idx.parent_code.get(city_code)
    else:
        city_code = _find_best_match(text, idx.city_names)
        if city_code:
            province_code = idx.parent_code.get(city_code)
        else:
            province_code = _find_best_match(text, idx.province_names)

    def _code_to_names(code: Optional[str]) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        if not code:
            return None, None, None
        path = idx.full_path_by_code.get(code, "")
        parts = [p for p in path.split("/") if p]
        if len(parts) >= 3:
            return parts[-3], parts[-2], parts[-1]
        if len(parts) == 2:
            return parts[-2], parts[-1], None
        if len(parts) == 1:
            return parts[-1], None, None
        return None, None, None

    # 以 district_code / city_code / province_code 的优先级来解码名称
    if district_code:
        return _code_to_names(district_code)
    if city_code:
        return _code_to_names(city_code)
    if province_code:
        return _code_to_names(province_code)

    return None, None, None


def parse_province_with_region_json(
    address: str, data: RegionJson
) -> Optional[str]:
    """仅从 address 文本解析出省名（不解析市/区）。

    Args:
        address: 地址文本，用于匹配省名。
        data: address.json 反序列化后的 RegionJson。

    Returns:
        解析出的省名；解析失败或 address 为空返回 None。
    """
    if not address or not address.strip():
        return None

    text = address.strip()
    idx = data.indexes

    province_code = _find_best_match(text, idx.province_names)
    if not province_code:
        return None

    path = idx.full_path_by_code.get(province_code, "")
    parts = [p for p in path.split("/") if p]
    if len(parts) >= 2:
        # province 通常为最后两段的倒数第二段：country/province
        return parts[-2]
    if len(parts) == 1:
        return parts[-1]
    return None


def parse_city_with_region_json(
    province_text: str,
    city_text: str,
    data: RegionJson,
) -> Optional[str]:
    """仅从省/市两个字段匹配市名（不解析区）。

    - 先从 `province_text` 解析出 province_code
    - 再在 `city_text` 中做最长匹配（使用 indexes.city_names）
    - 但只接受满足 `parent_code[city_code] == province_code` 的候选，避免跨省同名

    Args:
        province_text: 省名文本。
        city_text: 市名文本。
        data: address.json 结构化数据。

    Returns:
        匹配到的市名；失败返回 None。
    """
    if not province_text or not province_text.strip():
        return None
    if not city_text or not city_text.strip():
        return None

    idx = data.indexes

    province_code = _find_best_match(province_text.strip(), idx.province_names)
    if not province_code:
        return None

    # region 在指定省下找最长匹配 city
    best_city_code: Optional[str] = None
    best_len = 0
    for name, code in idx.city_names.items():
        if not name:
            continue
        if name not in city_text:
            continue
        if idx.parent_code.get(code) != province_code:
            continue
        if len(name) > best_len:
            best_len = len(name)
            best_city_code = code
    # endregion

    if not best_city_code:
        return None

    path = idx.full_path_by_code.get(best_city_code, "")
    parts = [p for p in path.split("/") if p]
    if len(parts) >= 3:
        # country/province/city
        return parts[-1]
    if len(parts) == 2:
        return parts[-1]
    if len(parts) == 1:
        return parts[-1]
    return None


def parse_district_with_region_json(
    province_text: str,
    city_text: str,
    district_text: str,
    data: RegionJson,
) -> Optional[str]:
    """仅从省/市/区三个字段匹配出区名（不解析 province/city）。

    Args:
        province_text: 省名文本。
        city_text: 市名文本。
        district_text: 区名文本。
        data: address.json 反序列化后的 RegionJson。

    Returns:
        匹配到的区名；失败返回 None。
    """
    if not province_text or not province_text.strip():
        return None
    if not city_text or not city_text.strip():
        return None
    if not district_text or not district_text.strip():
        return None

    idx = data.indexes

    province_code = _find_best_match(province_text.strip(), idx.province_names)
    if not province_code:
        return None

    city_code: Optional[str] = None
    best_city_len = 0
    for name, code in idx.city_names.items():
        if not name:
            continue
        if name not in city_text:
            continue
        if idx.parent_code.get(code) != province_code:
            continue
        if len(name) > best_city_len:
            best_city_len = len(name)
            city_code = code

    if not city_code:
        return None

    district_code: Optional[str] = None
    best_district_len = 0
    for name, code in idx.district_names.items():
        if not name:
            continue
        if name not in district_text:
            continue
        # district_code 的父节点必须是 city_code
        if idx.parent_code.get(code) != city_code:
            continue
        if len(name) > best_district_len:
            best_district_len = len(name)
            district_code = code

    if not district_code:
        return None

    path = idx.full_path_by_code.get(district_code, "")
    parts = [p for p in path.split("/") if p]
    if len(parts) >= 4:
        # country/province/city/district
        return parts[-1]
    if len(parts) == 3:
        return parts[-1]
    if len(parts) == 2:
        return parts[-1]
    return None
