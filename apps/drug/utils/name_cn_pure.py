"""纯中文药品名称清洗辅助函数.

提供纯中文药品名称的规则化清洗逻辑，供 ``5_cn_pure_cleansing`` worker 调用。

基于 ``trials_drug_name`` 表 ``category=cn_pure`` 约 10 万条 ``clean_name``
样本归纳规则。经 ``normalize_name`` 后绝大多数已是规范中文通用名/商品名
（如 ``阿莫西林胶囊``、``重组人胰岛素注射液``），**原样保留**为主。

本模块仅处理少量源数据噪声：
- 企业名称连写（``某某有限公司生产的…`` / 纯企业名误入）
- 药名首尾重复拼接
- 占位符（``暂无``、``待定``）与仅剂型残留（``注射用``、``片``）

剂型后缀保留在 clean_name 中，不在本模块剥离。

扩展方式：
- 每条清洗规则实现为一个独立函数：``rule_xxx(text: str) -> str``
- 在 ``clean_cn_pure_name`` 中按固定顺序显式调用
- 规则函数应保证：空输入返回 ``""``，非空输入返回处理后的字符串（不抛异常）

对外仅暴露 ``clean_cn_pure_name``；``rule_*`` 为单步规则，供审查与单测。
"""

from __future__ import annotations

import re

from common.str_utils import collapse_whitespace

# 企业主体后接生产/试制等说明，再跟药品名
_COMPANY_DRUG_CLAUSE_RE = re.compile(
    r"^.+?(?:有限公司|股份有限公司).{0,8}(?:生产|试制|提供|研制)的(.+)$"
)
# 独立企业名称（无药品成分提示）
_COMPANY_ONLY_RE = re.compile(
    r"^[\u4e00-\u9fff]{2,30}(?:药业|制药|生物|科技)?[\u4e00-\u9fff]{0,20}"
    r"(?:有限责任公司|股份有限公司|有限公司)$"
)
# 判断文本是否仍像药品名（含剂型或化学药名常见用字）
_DRUG_CONTENT_HINTS: tuple[str, ...] = (
    "片",
    "胶囊",
    "注射液",
    "注射用",
    "注射剂",
    "颗粒",
    "软膏",
    "滴眼液",
    "口服液",
    "疫苗",
    "乳膏",
    "栓剂",
    "贴剂",
    "吸入",
    "凝胶",
    "丸",
    "散",
    "糖浆",
    "混悬",
    "冻干",
    "单抗",
    "胰岛素",
    "干扰素",
    "霉素",
    "替尼",
    "地平",
    "普利",
    "沙星",
    "培南",
    "环素",
    "蝶呤",
    "唑",
    "汀",
    "苷",
    "碱",
    "酸",
    "钠",
    "钾",
    "氯",
    "铵",
    "酯",
    "醇",
    "酮",
    "胺",
    "复方",
    "联合",
)
# 仅剂型、无具体药名的无效残留
_DOSAGE_FORM_ONLY: frozenset[str] = frozenset(
    {
        "片",
        "胶囊",
        "注射液",
        "注射用",
        "注射剂",
        "颗粒",
        "软膏",
        "滴眼液",
        "口服液",
        "乳膏",
        "栓剂",
        "贴剂",
        "凝胶",
        "丸",
        "散",
        "糖浆",
        "搽剂",
        "洗剂",
    }
)
# 无有效药品信息的占位文本
_INVALID_PLACEHOLDERS: frozenset[str] = frozenset(
    {
        "暂无",
        "待定",
        "未知",
        "不详",
        "无",
        "未明确",
        "不明确",
        "未定",
    }
)


def rule_strip_whitespace(text: str) -> str:
    """规则：去除首尾空白并折叠连续空白."""
    return collapse_whitespace(text)


def rule_strip_exact_half_duplication(text: str) -> str:
    """规则：去掉首尾完全重复拼接的药名.

    Example:
        - ``"注射用多西他赛聚合物胶束注射用多西他赛聚合物胶束"``
          -> ``"注射用多西他赛聚合物胶束"``
        - ``"阿莫西林胶囊"`` -> 不变
    """
    if not text or len(text) < 8:
        return text

    half = len(text) // 2
    if text[:half] == text[half : half * 2]:
        return text[:half].strip()
    return text


def rule_extract_drug_after_company_clause(text: str) -> str:
    """规则：从「企业主体 + 生产/试制/提供/研制 + 的 + 药名」中提取药品部分.

    Example:
        - ``"北京民海生物科技有限公司生产的吸附无细胞百白破联合疫苗"``
          -> ``"吸附无细胞百白破联合疫苗"``
        - ``"湖南天地恒一制药有限公司试制的非洛地平缓释片"`` -> ``"非洛地平缓释片"``
        - ``"浙江浙北药业有限公司提供的拉米夫定片"`` -> ``"拉米夫定片"``
    """
    if not text:
        return ""
    match = _COMPANY_DRUG_CLAUSE_RE.match(text)
    if match:
        return match.group(1).strip()
    return text


def _looks_like_drug_name(text: str) -> bool:
    """判断文本是否含有药品成分提示（剂型或化学药名常见用字）."""
    return any(hint in text for hint in _DRUG_CONTENT_HINTS)


def rule_clear_standalone_company_name(text: str) -> str:
    """规则：清除误入的纯企业名称（无药品成分）.

    Example:
        - ``"广东君益康制药股份有限公司"`` -> ``""``
        - ``"山东新时代药业有限公司"`` -> ``""``
        - ``"非洛地平缓释片"`` -> 不变
    """
    if not text:
        return ""
    if _looks_like_drug_name(text):
        return text
    if _COMPANY_ONLY_RE.fullmatch(text):
        return ""
    if ("有限公司" in text or "股份有限公司" in text) and len(text) <= 24:
        return ""
    return text


def rule_clear_dosage_form_only(text: str) -> str:
    """规则：清除仅含剂型、无具体药名的无效残留.

    Example:
        - ``"注射用"`` -> ``""``
        - ``"片"`` -> ``""``
        - ``"阿莫西林片"`` -> 不变
    """
    if not text:
        return ""
    if text in _DOSAGE_FORM_ONLY:
        return ""
    return text


def rule_clear_invalid_placeholders(text: str) -> str:
    """规则：清除占位/待定类无效名称.

    Example:
        - ``"暂无"`` -> ``""``
        - ``"待定"`` -> ``""``
        - ``"艾坦"`` -> 不变（有效商品名）
    """
    if not text:
        return ""
    if text in _INVALID_PLACEHOLDERS:
        return ""
    return text


def clean_cn_pure_name(text: str | None) -> str:
    """纯中文药品名称清洗统一入口.

    处理顺序:
        1. 去首尾空白
        2. 首尾重复拼接去重
        3. 企业主体句式中提取药名
        4. 清除纯企业名误入
        5. 清除仅剂型残留
        6. 清除占位符

    Args:
        text: 待清洗的 clean_name（可能为 None 或仅空白）

    Returns:
        清洗后的名称；输入为空时返回空字符串

    Example:
        - ``"阿莫西林胶囊"`` -> 不变
        - ``"注射用多西他赛聚合物胶束注射用多西他赛聚合物胶束"``
          -> ``"注射用多西他赛聚合物胶束"``
        - ``"北京民海生物科技有限公司生产的吸附无细胞百白破联合疫苗"``
          -> ``"吸附无细胞百白破联合疫苗"``
        - ``"广东君益康制药股份有限公司"`` -> ``""``
        - ``"注射用"`` -> ``""``
        - ``"暂无"`` -> ``""``
        - ``None`` -> ``""``
    """
    if not text:
        return ""

    result = rule_strip_whitespace(text)
    if not result:
        return ""

    result = rule_strip_exact_half_duplication(result)
    result = rule_extract_drug_after_company_clause(result)
    result = rule_clear_standalone_company_name(result)
    result = rule_clear_dosage_form_only(result)
    result = rule_clear_invalid_placeholders(result)

    return result
