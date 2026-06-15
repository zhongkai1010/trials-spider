"""selectolax 节点文本提取公共辅助函数."""

from __future__ import annotations

from typing import Any


def extract_node_text(node: Any) -> str:
    """从 selectolax 节点提取文本内容。

    Args:
        node: selectolax.parser.HTMLParser 的节点对象。

    Returns:
        去除首尾空白的文本字符串；节点为 None 时返回空字符串。
    """
    if node is None:
        return ""
    fn = getattr(node, "text", None)
    if callable(fn):
        t = fn(deep=True, separator=" ", strip=True)
        return (t if isinstance(t, str) else str(t or "")).strip()
    return (str(getattr(node, "text", "") or "")).strip()
