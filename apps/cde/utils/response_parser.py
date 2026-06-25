"""CDE API 响应 JSON 解析公共工具.

多个 Worker 需要从不同接口的响应 JSON 中提取 records 列表，
解析逻辑高度重复（仅 ``data`` / ``records`` 键名一致），
统一抽取到本模块，避免在各 Worker 中重复定义。
"""

from typing import Any


def records_from_api_response(
    data: dict[str, Any],
    inner_key: str = "data",
    list_key: str = "records",
) -> list[dict[str, Any]]:
    """从 CDE 接口响应 JSON 中取出 records 列表。

    CDE 列表接口（getCliniCalList / getPostMarketList / getYfbListHc 等）
    返回结构一致：外层 dict，内层 ``data`` 含 ``records`` 列表。
    本函数统一容错处理：缺失键或类型不符时返回空列表。

    Args:
        data: 接口响应 JSON。
        inner_key: 内层数据节点的键名，默认 ``"data"``。
        list_key: records 列表的键名，默认 ``"records"``。

    Returns:
        解析后的 dict 列表（已过滤非 dict 元素）。
    """
    inner = data.get(inner_key)
    if not isinstance(inner, dict):
        inner = {}
    raw = inner.get(list_key)
    if not isinstance(raw, list):
        return []
    return [r for r in raw if isinstance(r, dict)]
