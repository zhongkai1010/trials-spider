"""
地址解析工具模块

提供地址解析功能，提取省市区信息。
"""

import warnings
from typing import Optional, Tuple

# 抑制 cpca 库的 pkg_resources 弃用警告
warnings.filterwarnings("ignore", message=".*pkg_resources.*", category=UserWarning)  # noqa: E402

import cpca  # type: ignore[import-untyped]  # noqa: E402


def parse_address(address: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """解析地址，提取省市区信息

    Args:
        address: 地址字符串

    Returns:
        Tuple[Optional[str], Optional[str], Optional[str]]: (省, 市, 区)
    """
    if not address or not address.strip():
        return None, None, None

    try:
        # 使用 cpca 解析地址
        result = cpca.transform([address])
        if result is not None and len(result) > 0:
            province = result.iloc[0]["省"]
            city = result.iloc[0]["市"]
            district = result.iloc[0]["区"]

            # 处理空值（cpca 可能返回空字符串或 NaN）
            province = province if province and str(province).strip() != "" else None
            city = city if city and str(city).strip() != "" else None
            district = district if district and str(district).strip() != "" else None

            # 如果市级为"市辖区"或"县"，则替换为省份（通常是直辖市或省直管县的情况）
            if city in ("市辖区", "县") and province:
                city = province

            # 如果市级为"省直辖县级行政区划"，则使用区县作为城市
            if city == "省直辖县级行政区划" and district:
                city = district

            return province, city, district
    except Exception:
        # 如果解析失败，返回 None
        pass

    return None, None, None
