"""相似度计算与中文相似度匹配辅助函数。"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence

# 数字语义标记（如 一/二/三）。
DEFAULT_NUMERIC_TOKEN_MARKERS = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十"]

# 相似度计算前的中文机构名称去噪关键字（硬编码）。
DEFAULT_CN_SIMILARITY_NOISE_KEYWORDS = ["院", "市", "区", "保健院", "学院"]


def denoise_cn_institution_text(
    text: str | None,
    *,
    keywords: Sequence[str] | None = None,
) -> str:
    """去掉中文机构名称中用于相似度比较的“噪声词”。（硬编码关键词为默认值）

    说明：
    - 用于相似度计算前的预处理；对候选与标准名称应使用同一规则。
    - 仅删除关键词本身，不做复杂同义替换。
    - 若删除后变为空字符串，则回退为原始 trim 后的字符串，避免把有效名称清空。

    Args:
        text: 输入文本。
        keywords: 关键词列表；为 None 时使用 DEFAULT_CN_SIMILARITY_NOISE_KEYWORDS。

    Returns:
        去噪后的字符串（trim 后）。
    """
    s = (text or "").strip()
    if not s:
        return ""
    keys = list(keywords) if keywords is not None else DEFAULT_CN_SIMILARITY_NOISE_KEYWORDS
    keys = [str(k).strip() for k in keys if str(k).strip()]
    if not keys:
        return s
    # 按长度降序，避免短词先替换导致长词残留处理异常。
    keys = sorted(set(keys), key=len, reverse=True)
    result = s
    for k in keys:
        result = result.replace(k, "")
    result = result.strip()
    return result if result else s


def build_cn_similarity_standard_indexes(
    standard_pairs: list[tuple[int, str, str, str, str]],
) -> tuple[
    list[str],
    dict[str, tuple[int, str, str, str]],
    dict[tuple[str, str], list[str]],
    list[str],
]:
    """由标准机构拉取结果构造 cn_similarity 所需的名称索引与按省+市分桶数据.

    Args:
        standard_pairs: 每项为 (standard_id, province, city, district, name), 与
            fetch_all_standard_names_with_region_and_id 返回值一致.

    Returns:
        (standard_clean_names_all, standard_region_by_name, standard_names_by_province_city,
        standard_names_no_province):
        - standard_clean_names_all: 全量名称去重列表(保序)
        - standard_region_by_name: name -> (id, province, city, district), 同名后者覆盖前者
        - standard_names_by_province_city: (省, 市) 均已 trim; 标准库无市则为 (省, "")
        - standard_names_no_province: 标准库未填省的名称列表(去重保序)
    """
    standard_clean_names_all: list[str] = []
    standard_region_by_name: dict[str, tuple[int, str, str, str]] = {}
    seen_all: set[str] = set()
    seen_by_region: dict[tuple[str, str], set[str]] = defaultdict(set)
    standard_names_by_province_city: dict[tuple[str, str], list[str]] = defaultdict(list)
    standard_names_no_province: list[str] = []
    seen_no_province: set[str] = set()

    for sid, province, city, district, name in standard_pairs:
        standard_region_by_name[name] = (sid, province, city, district)
        if name not in seen_all:
            seen_all.add(name)
            standard_clean_names_all.append(name)

        prov_key = (province or "").strip()
        cit_key = (city or "").strip()
        if not prov_key:
            if name not in seen_no_province:
                seen_no_province.add(name)
                standard_names_no_province.append(name)
        else:
            bucket_key = (prov_key, cit_key)
            if name not in seen_by_region[bucket_key]:
                seen_by_region[bucket_key].add(name)
                standard_names_by_province_city[bucket_key].append(name)

    return (
        standard_clean_names_all,
        standard_region_by_name,
        dict(standard_names_by_province_city),
        standard_names_no_province,
    )


def standard_name_pool_for_row(
    source_province: str,
    source_city: str,
    *,
    use_province_bucket: bool,
    standard_clean_names_all: list[str],
    standard_names_by_province_city: dict[tuple[str, str], list[str]],
    standard_names_no_province: list[str],
    fallback_all_when_bucket_empty: bool,
) -> list[str]:
    """根据候选省/市选择用于 rapidfuzz 的标准名称列表.

    - 未启用分桶: 始终返回全量去重列表.
    - 候选省名为空: 返回全量(与历史行为一致).
    - 候选有省: 使用桶键 (省, 市), 市可为空字符串; 与「标准未填省」列表合并去重; 空桶且允许回退则全量.

    Args:
        source_province: 候选机构 province 字段.
        source_city: 候选机构 city 字段.
        use_province_bucket: 是否按地理分桶(配置名保留 province, 实际为省+市).
        standard_clean_names_all: 全量标准名称.
        standard_names_by_province_city: 按 (省, 市) 分桶的标准名称.
        standard_names_no_province: 标准库未填省的名称.
        fallback_all_when_bucket_empty: 桶合并为空时是否回退全量.

    Returns:
        用于相似度计算的名称列表.
    """
    if not use_province_bucket:
        return standard_clean_names_all

    p = (source_province or "").strip()
    if not p:
        return standard_clean_names_all

    c = (source_city or "").strip()
    bucket_key = (p, c)
    bucket = standard_names_by_province_city.get(bucket_key) or []
    seen: set[str] = set()
    merged: list[str] = []
    for x in bucket:
        if x not in seen:
            seen.add(x)
            merged.append(x)
    for x in standard_names_no_province:
        if x not in seen:
            seen.add(x)
            merged.append(x)

    if merged:
        return merged
    if fallback_all_when_bucket_empty:
        return standard_clean_names_all
    return []


def normalize_min_similarity_threshold(v: float) -> float:
    """归一化相似度阈值为 0.0~1.0。

    约定：
    - v <= 0：视为 0.0（不过滤）
    - 0 < v <= 1：直接使用
    - v > 1：兼容按百分制填写（例如 80 表示 0.8）

    Args:
        v: 原始阈值配置。

    Returns:
        归一化后的阈值（0.0~1.0）。
    """
    try:
        x = float(v)
    except Exception:
        return 0.0
    if x <= 0:
        return 0.0
    if x > 1.0:
        x = x / 100.0
    if x < 0.0:
        return 0.0
    if x > 1.0:
        return 1.0
    return x


def extract_numbers(
    text: str | None,
    token_markers: Sequence[str] | None = None,
) -> list[str]:
    """提取字符串中的数字/标记片段（按出现顺序）。

    Args:
        text: 输入文本；为 None 时按空字符串处理。
        token_markers: 额外标记数组，例如 ["一", "二", "三"]。为 None 时仅提取阿拉伯数字。

    Returns:
        按出现顺序返回标记列表，例如：
        - "A1-B20" -> ["1", "20"]
        - token_markers=["一","二"] 时，"第一附属医院" -> ["一"]
    """
    s = (text or "").strip()
    if not s:
        return []

    # region 1. 先提取阿拉伯数字
    hits: list[tuple[int, str]] = [(m.start(), m.group(0)) for m in re.finditer(r"\d+", s)]
    # endregion

    # region 2. 再提取自定义标记（如“一/二/三”）
    if token_markers:
        markers = [str(x).strip() for x in token_markers if str(x).strip()]
        if markers:
            # 按长度降序，避免短标记吞掉长标记（例如 “十” 与 “十一”）。
            markers = sorted(set(markers), key=len, reverse=True)
            marker_pattern = "|".join(re.escape(m) for m in markers)
            for m in re.finditer(marker_pattern, s):
                hits.append((m.start(), m.group(0)))
    # endregion

    # region 3. 按出现顺序输出
    hits.sort(key=lambda x: x[0])
    result = [token for _, token in hits]
    # endregion
    return result


def apply_numeric_consistency_penalty(
    base_score_01: float,
    source_name: str | None,
    target_name: str | None,
    token_markers: Sequence[str] | None = None,
) -> float:
    """按数字一致性对基础相似度分数施加惩罚。

    规则：
    - 源和目标都不含数字：不惩罚；
    - 源和目标都含数字且数字集合不同：强惩罚（乘 0.35）；
    - 仅一侧含数字：中惩罚（乘 0.60）；
    - 数字集合一致：不惩罚。

    Args:
        base_score_01: 基础相似度分数（0~1）。
        source_name: 源名称。
        target_name: 目标名称。
        token_markers: 额外数字语义标记数组，例如 ["一", "二", "三"]。

    Returns:
        惩罚后的分数（0~1）。
    """
    x = max(0.0, min(1.0, float(base_score_01)))
    src_nums = extract_numbers(source_name, token_markers=token_markers)
    tgt_nums = extract_numbers(target_name, token_markers=token_markers)

    if not src_nums and not tgt_nums:
        return x
    if src_nums and tgt_nums:
        if set(src_nums) == set(tgt_nums):
            return x
        return max(0.0, min(1.0, x * 0.35))
    return max(0.0, min(1.0, x * 0.60))


def _apply_numeric_consistency_penalty(
    base_score_01: float,
    source_name: str | None,
    target_name: str | None,
    *,
    token_markers: Sequence[str] | None = None,
) -> float:
    """内部封装：数字一致性惩罚（供汇总函数调用）。"""
    return apply_numeric_consistency_penalty(
        base_score_01,
        source_name,
        target_name,
        token_markers=token_markers,
    )


def apply_prefix2_consistency_adjustment(
    base_score_01: float,
    source_name: str | None,
    target_name: str | None,
    *,
    prefix_len: int = 2,
    boost: float = 0.05,
    mismatch_multiplier: float = 0.90,
) -> float:
    """按前缀一致性对基础相似度分数做加/减分。

    规则（仅当源和目标都至少 prefix_len 个字符时生效）：
    - 前 prefix_len 个字符相同：加分（+boost，上限 1.0）
    - 不相同：降分（乘 mismatch_multiplier，下限 0.0）

    Args:
        base_score_01: 基础相似度分数（0~1）。
        source_name: 源名称。
        target_name: 目标名称。
        prefix_len: 前缀长度（默认 2）。
        boost: 一致时加分值（默认 0.05）。
        mismatch_multiplier: 不一致时乘数（默认 0.90）。

    Returns:
        调整后的分数（0~1）。
    """
    x = max(0.0, min(1.0, float(base_score_01)))
    n = int(prefix_len) if prefix_len else 0
    if n <= 0:
        return x

    s = (source_name or "").strip()
    t = (target_name or "").strip()
    if len(s) < n or len(t) < n:
        return x

    sp = s[:n]
    tp = t[:n]
    if sp == tp:
        return max(0.0, min(1.0, x + float(boost)))
    return max(0.0, min(1.0, x * float(mismatch_multiplier)))


def _apply_prefix2_consistency_adjustment(
    base_score_01: float,
    source_name: str | None,
    target_name: str | None,
) -> float:
    """内部封装：前2字一致性加减分（供汇总函数调用）。"""
    return apply_prefix2_consistency_adjustment(
        base_score_01,
        source_name,
        target_name,
    )


def apply_center_phrase_penalty(
    base_score_01: float,
    source_name: str | None,
    target_name: str | None,
    *,
    penalty_multiplier: float = 0.85,
) -> float:
    """针对“中心”被误匹配为“中”的情况施加惩罚。

    触发条件（按用户经验规则）：
    - source 含 “中心”
    - target 不含 “中心”
    - target 含 “中”

    Args:
        base_score_01: 基础相似度分数（0~1）。
        source_name: 源名称。
        target_name: 目标名称。
        penalty_multiplier: 触发时的乘数（默认 0.85）。

    Returns:
        惩罚后的分数（0~1）。
    """
    x = max(0.0, min(1.0, float(base_score_01)))
    s = (source_name or "").strip()
    t = (target_name or "").strip()
    if not s or not t:
        return x
    if "中心" not in s:
        return x
    if "中心" in t:
        return x
    if "中" not in t:
        return x
    return max(0.0, min(1.0, x * float(penalty_multiplier)))


def _apply_center_phrase_penalty(
    base_score_01: float,
    source_name: str | None,
    target_name: str | None,
) -> float:
    """内部封装：“中心/中”短匹配惩罚（供汇总函数调用）。"""
    return apply_center_phrase_penalty(
        base_score_01,
        source_name,
        target_name,
    )


def apply_cn_similarity_adjustments(
    base_score_01: float,
    source_name: str | None,
    target_name: str | None,
    *,
    numeric_token_markers: Sequence[str] | None = None,
) -> float:
    """汇总 cn_similarity 的各类惩罚/加减分规则，返回最终分数（0~1）。

    说明：
    - 该函数用于把多条规则集中管理，避免 task.py 逐个调用，便于后续追加新规则。
    - 规则顺序（当前）：
      1) 数字一致性惩罚
      2) 前2字一致性加减分
      3) “中心”被误匹配为“中”的惩罚

    Args:
        base_score_01: 基础相似度分数（0~1）。
        source_name: 源名称。
        target_name: 目标名称。
        numeric_token_markers: 数字语义标记（如 一/二/三）；为 None 时不额外提取。

    Returns:
        调整后的分数（0~1）。
    """
    # 数字一致性惩罚。
    x = _apply_numeric_consistency_penalty(
        base_score_01,
        source_name,
        target_name,
        token_markers=numeric_token_markers,
    )
    # 前2字一致性加减分。
    x = _apply_prefix2_consistency_adjustment(
        x,
        source_name,
        target_name,
    )
    # “中心”被误匹配为“中”的惩罚。
    x = _apply_center_phrase_penalty(
        x,
        source_name,
        target_name,
    )
    return max(0.0, min(1.0, float(x)))
