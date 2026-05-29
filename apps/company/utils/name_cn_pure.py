"""纯中文申办方名称清洗辅助函数.

提供纯中文企业/机构名称的规则化清洗逻辑，供 ``5_cn_pure_cleansing`` worker 调用。

扩展方式：
- 每条清洗规则实现为一个独立函数：``rule_xxx(text: str) -> str``
- 在 ``clean_cn_pure_name`` 中按固定顺序显式调用，并在调用处写清规则说明
- 规则函数应保证：空输入返回 ``""``，非空输入返回处理后的字符串（不抛异常）
"""

from __future__ import annotations

import re


def rule_strip_whitespace(text: str) -> str:
    """规则：去除首尾空白.

    Args:
        text: 当前名称文本

    Returns:
        去除首尾空白后的文本
    """
    return text.strip()


def rule_remove_all_whitespace(text: str) -> str:
    """规则：删除文本中全部空白（首尾及中间）.

    Args:
        text: 当前名称文本

    Returns:
        去除全部空白后的文本

    Example:
        - ``" 北京 协和 医院 "`` -> ``"北京协和医院"``
        - ``"某某公司 北京"`` -> ``"某某公司北京"``
    """
    if not text:
        return ""
    return re.sub(r"\s+", "", text)


def rule_take_first_company(text: str) -> str:
    """规则：按首个「公司」一刀切拆分，保留前半段（含该「公司」）.

    在文本中定位第一个「公司」，截断并保留其之前的内容及该「公司」二字；
    若无后续内容则原样返回。

    Args:
        text: 当前名称文本

    Returns:
        截取后的文本；不含「公司」或无截断点时原样返回

    Example:
        - ``"成都百利多特生物药业有限责任公司四川百利药业有限责任公司"``
          -> ``"成都百利多特生物药业有限责任公司"``
        - ``"成都迈科康生物科技有限公司上海迈科康生物科技有限公司"``
          -> ``"成都迈科康生物科技有限公司"``
        - ``"北京某某公司"`` -> ``"北京某某公司"``（仅一家企业，不变）
        - ``"北京协和医院"`` -> ``"北京协和医院"``（无「公司」，不变）
    """
    if not text or "公司" not in text:
        return text

    idx = text.find("公司")
    first = text[: idx + len("公司")]
    if first == text:
        return text
    return first


# ---------------------------------------------------------------------------
# 后续在此文件追加 rule_* 函数，并在 clean_cn_pure_name 中按序调用
# ---------------------------------------------------------------------------


def clean_cn_pure_name(text: str | None) -> str:
    """纯中文申办方名称清洗统一入口.

    按下方注释顺序依次应用各条 ``rule_*`` 函数；顺序会影响最终结果。
    某条规则无匹配时，对应函数应原样返回入参文本。

    Args:
        text: 待清洗的 clean_name（可能为 None 或仅空白）

    Returns:
        清洗后的名称；输入为空时返回空字符串
    """
    if not text:
        return ""

    # region 1. 初始化
    result = text.strip()
    # endregion

    # region 2. 按序执行清洗规则（新增规则时在此追加调用与注释）
    # 规则 1：去除首尾空白
    result = rule_strip_whitespace(result)

    # 规则 2：去掉全部空白并合并（如「北京 协和 医院」→「北京协和医院」）
    result = rule_remove_all_whitespace(result)

    # 规则 3：按首个「公司」一刀切，保留前半段
    result = rule_take_first_company(result)

    # endregion

    return result
