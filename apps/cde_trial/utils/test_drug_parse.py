"""从 CDE ``test_drug`` JSON 项中的 ``name`` / ``usage`` 拼接串解析结构化字段。"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import orjson


def _between(text: str, start_marker: str, end_marker: str | None) -> str:
    """取 ``start_marker`` 之后到 ``end_marker`` 之前（不含标记）的子串；无结束标记则取到串尾。

    Args:
        text: 原始文本。
        start_marker: 起始标记（含冒号等字面量）。
        end_marker: 结束标记；为 None 时表示取到字符串末尾。

    Returns:
        去掉首尾空白后的子串；找不到起始标记时返回空字符串。
    """
    if not text:
        return ""
    start_idx = text.find(start_marker)
    if start_idx == -1:
        return ""
    start = start_idx + len(start_marker)
    if not end_marker:
        return text[start:].strip()
    end_idx = text.find(end_marker, start)
    if end_idx == -1:
        return text[start:].strip()
    return text[start:end_idx].strip()


def _chinese_generic_name_tag(text: str) -> Tuple[str, int]:
    """解析中文通用名起始标记（兼容 ``中文通用名:`` 与 ``文通用名:``）。

    Args:
        text: ``name`` 字段全文。

    Returns:
        (所用标记字符串, 该标记在 text 中的下标)；均找不到时返回 ("", -1)。
    """
    for tag in ("中文通用名:", "文通用名:"):
        idx = text.find(tag)
        if idx != -1:
            return tag, idx
    return "", -1


def parse_test_drug_name(raw: str | None) -> Dict[str, str]:
    """从 ``name`` 拼接串解析中文/英文通用名与商品名称。

    典型格式：``中文通用名:xxx英文通用名:yyy商品名称:zzz``。

    Args:
        raw: JSON 中 ``name`` 字段；为 None 或空时各字段为空字符串。

    Returns:
        键为 ``generic_name_cn``、``generic_name_en``、``product_name`` 的字典。
    """
    s = (raw or "").strip()
    if not s:
        return {"generic_name_cn": "", "generic_name_en": "", "product_name": ""}

    tag_cn, idx_cn = _chinese_generic_name_tag(s)
    if idx_cn == -1 or not tag_cn:
        return {"generic_name_cn": "", "generic_name_en": "", "product_name": ""}

    generic_name_cn = _between(s, tag_cn, "英文通用名:")
    generic_name_en = _between(s, "英文通用名:", "商品名称:")
    product_name = _between(s, "商品名称:", None)
    return {
        "generic_name_cn": generic_name_cn.strip(),
        "generic_name_en": generic_name_en.strip(),
        "product_name": product_name.strip(),
    }


def parse_test_drug_usage(raw: str | None) -> Dict[str, str]:
    """从 ``usage`` 拼接串解析剂型、规格、用法用量、用药时程。

    典型格式：``剂型:…规格:…用法用量:…用药时程:…``。

    Args:
        raw: JSON 中 ``usage`` 字段；为 None 或空时各字段为空字符串。

    Returns:
        键为 ``dosage_form``、``specification``、``dosage_usage``、``treatment_duration`` 的字典。
    """
    s = (raw or "").strip()
    if not s:
        return {
            "dosage_form": "",
            "specification": "",
            "dosage_usage": "",
            "treatment_duration": "",
        }
    return {
        "dosage_form": _between(s, "剂型:", "规格:"),
        "specification": _between(s, "规格:", "用法用量:"),
        "dosage_usage": _between(s, "用法用量:", "用药时程:"),
        "treatment_duration": _between(s, "用药时程:", None),
    }


def load_test_drug_items(raw: str | bytes | None) -> List[Dict[str, Any]]:
    """将 ``test_drug`` 列中的 JSON 解析为对象列表（仅保留 ``dict`` 元素）。

    Args:
        raw: ``cde_trials.test_drug`` 单元格，可为 str、bytes 或 None。

    Returns:
        JSON 为数组时返回其中 ``dict`` 项；解析失败、非数组或空输入时返回空列表。
    """
    if raw is None:
        return []
    if isinstance(raw, bytes):
        payload = raw.strip()
        if not payload:
            return []
    else:
        s = str(raw).strip()
        if not s:
            return []
        payload = s.encode("utf-8")
    try:
        data = orjson.loads(payload)
    except (orjson.JSONDecodeError, ValueError, TypeError):
        return []
    if not isinstance(data, list):
        return []
    return [el for el in data if isinstance(el, dict)]
