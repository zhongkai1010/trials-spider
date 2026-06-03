"""申办方名称噪声词去除辅助函数."""

from __future__ import annotations

from collections.abc import Sequence


def remove_company_name_noise(
    text: str | None,
    *,
    keywords: Sequence[str] | None = None,
) -> str:
    """从 clean_name 中移除配置的噪声关键词.

    按关键词长度降序替换，避免短词先删导致长词残留。
    若删除后为空，则回退为原始 trim 后文本，避免有效名称被清空。

    Args:
        text: 待处理的 clean_name；为 None 时返回空字符串
        keywords: 噪声词列表（来自 config.ini）；为空时不处理

    Returns:
        去噪后的名称

    Example:
        - ``"成都百利药业有限责任公司"`` + 关键词「有限责任公司」-> ``"成都百利药业"``
    """
    s = (text or "").strip()
    if not s:
        return ""

    keys = [str(k).strip() for k in (keywords or []) if str(k).strip()]
    if not keys:
        return s

    keys = sorted(set(keys), key=len, reverse=True)
    result = s
    for key in keys:
        result = result.replace(key, "")
    result = result.strip()
    return result if result else s
