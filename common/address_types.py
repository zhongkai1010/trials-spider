from dataclasses import dataclass, field
from typing import Dict, List, Optional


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
