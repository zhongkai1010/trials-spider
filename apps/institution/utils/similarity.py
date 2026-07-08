"""相似度计算与中文机构匹配辅助函数。"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

# 数字语义标记（如 一/二/三），用于机构名称中的院区/序号比对。
DEFAULT_NUMERIC_TOKEN_MARKERS = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十"]

# 默认不再硬删除“学院/保健院/市/区/院”等业务词，避免短名被过度放大。
DEFAULT_CN_SIMILARITY_NOISE_KEYWORDS: list[str] = []


@dataclass(frozen=True)
class StandardAliasEntry:
    """标准机构参与相似度匹配的一条名称候选。"""

    uid: str # 标准机构唯一标识
    institution_name: str # 标准机构名称
    standard_clean_name: str # 标准机构 clean_name
    alias_name: str # 标准机构别名
    alias_type: str # 别名类型
    country: str # 国家
    province: str # 省份
    city: str # 城市
    district: str # 区县
    address: str # 地址


@dataclass(frozen=True)
class StandardAliasIndexes:
    """标准机构名称候选索引。"""

    entries: list[StandardAliasEntry] # 标准机构候选列表
    alias_to_entries: dict[str, list[StandardAliasEntry]] # 别名到候选的反向索引
    entries_by_province: dict[str, list[StandardAliasEntry]] # 按省份分桶的候选列表
    entries_by_province_city: dict[tuple[str, str], list[StandardAliasEntry]] # 按省市分桶的候选列表
    entries_without_province: list[StandardAliasEntry] # 未填省份的候选列表


@dataclass(frozen=True)
class SimilarityScoreResult:
    """单个相似度候选的评分结果。"""

    target: StandardAliasEntry # 标准机构候选
    raw_similarity: float # rapidfuzz 原始相似度（0~1）
    adjusted_similarity: float # 调整后的相似度（0~1）
    region_match_level: str # 地区匹配等级，见 ``region_match_level``
    is_ambiguous: bool # True 表示别名无法唯一定位标准机构。
    penalty_reasons: list[str] # 调整原因列表


def denoise_cn_institution_text(
    text: str | None,
    *,
    keywords: Sequence[str] | None = None,
) -> str:
    """去掉中文机构名称中配置指定的相似度弱化词。

    处理流程：
    1. 空值校验，无文本时直接返回空字符串。
    2. 读取配置关键词；未配置时原样返回，避免误删业务词。
    3. 按词长降序逐个替换，防止短词先删导致长词残留。
    4. 若去噪后为空，则回退为原始 trim 文本。

    Args:
        text: 输入文本。
        keywords: 关键词列表；为 None 时使用 ``DEFAULT_CN_SIMILARITY_NOISE_KEYWORDS``。

    Returns:
        去噪后的字符串；若去噪结果为空则返回原始 trim 文本。
    """
    # region 1. 基础校验
    s = (text or "").strip()
    if not s:
        return ""
    # endregion

    # region 2. 按配置词弱化名称
    keys = list(keywords) if keywords is not None else DEFAULT_CN_SIMILARITY_NOISE_KEYWORDS
    keys = [k.strip() for k in keys if k.strip()]
    if not keys:  # 未配置弱化词时保持原样
        return s

    keys = sorted(set(keys), key=len, reverse=True)  # 长词优先，避免短词误删
    result = s
    for key in keys:  # 逐词删除配置的弱化片段
        result = result.replace(key, "")
    result = result.strip()
    # endregion

    return result if result else s  # 去噪后为空则回退原值


def build_standard_alias_indexes(rows: Sequence[Mapping[str, object]]) -> StandardAliasIndexes:
    """构建标准机构相似度候选索引。

    处理流程：
    1. 逐条展开标准机构的 clean_name、name 与 aliases JSON。
    2. 按 ``(uid, alias_name, alias_type)`` 去重，保留多个目标避免同名覆盖。
    3. 建立 alias 反向索引与省、省市、无省份分桶，供候选池选择使用。

    Args:
        rows: 标准机构记录，每项至少含 uid/name/clean_name/aliases/地区字段。

    Returns:
        标准机构名称候选索引。
    """
    entries: list[StandardAliasEntry] = []
    seen: set[tuple[str, str, str]] = set()

    # region 1. 展开标准机构可匹配名称
    for row in rows:
        base = _standard_row_base(row)  # 提取 uid、name、地区等基础字段
        if not base["uid"] or not base["institution_name"]:  # 缺 uid 或主名称则跳过
            continue
        for alias_name, alias_type in _iter_standard_alias_names(row):  # 展开 clean_name/name/aliases
            key = (base["uid"], alias_name, alias_type)
            if key in seen:  # 同一机构同一别名来源只保留一条
                continue
            seen.add(key)
            entries.append(
                StandardAliasEntry(
                    uid=base["uid"],
                    institution_name=base["institution_name"],
                    standard_clean_name=base["standard_clean_name"],
                    alias_name=alias_name,
                    alias_type=alias_type,
                    country=base["country"],
                    province=base["province"],
                    city=base["city"],
                    district=base["district"],
                    address=base["address"],
                )
            )
    # endregion

    # region 2. 建立 alias 与地区分桶索引
    alias_to_entries: dict[str, list[StandardAliasEntry]] = defaultdict(list)
    entries_by_province: dict[str, list[StandardAliasEntry]] = defaultdict(list)
    entries_by_province_city: dict[tuple[str, str], list[StandardAliasEntry]] = defaultdict(list)
    entries_without_province: list[StandardAliasEntry] = []

    for entry in entries:
        alias_to_entries[entry.alias_name].append(entry)  # 反向索引：别名 → 候选列表
        if entry.province:
            entries_by_province[entry.province].append(entry)  # 按省分桶
            entries_by_province_city[(entry.province, entry.city)].append(entry)  # 按省市分桶
        else:
            entries_without_province.append(entry)  # 标准库未填省名的候选
    # endregion

    return StandardAliasIndexes(
        entries=entries,
        alias_to_entries=dict(alias_to_entries),
        entries_by_province=dict(entries_by_province),
        entries_by_province_city=dict(entries_by_province_city),
        entries_without_province=entries_without_province,
    )


def build_cn_similarity_standard_indexes(
    standard_pairs: list[tuple[str, str, str, str, str, str]],
) -> StandardAliasIndexes:
    """兼容旧调用的标准机构索引构建入口。

    将 ``fetch_all_names_with_region_and_uid`` 返回的元组列表转为行字典，
    再委托 ``build_standard_alias_indexes`` 构建索引。

    Args:
        standard_pairs: 每项为 ``(uid, province, city, district, match_name, institution_name)``。

    Returns:
        标准机构名称候选索引。
    """
    rows = [
        {
            "uid": uid,
            "name": institution_name,
            "clean_name": match_name,
            "aliases": "[]",
            "country": "",
            "province": province,
            "city": city,
            "district": district,
            "address": "",
        }
        for uid, province, city, district, match_name, institution_name in standard_pairs
    ]
    return build_standard_alias_indexes(rows)  # 委托新版索引构建


def select_standard_alias_pool(
    source_province: str,
    source_city: str,
    *,
    indexes: StandardAliasIndexes,
    use_province_bucket: bool,
    fallback_all_when_bucket_empty: bool,
) -> list[StandardAliasEntry]:
    """按省份优先选择标准机构候选池。

    处理流程：
    1. 未启用分桶时返回全量候选。
    2. 来源无省时返回全量候选（与历史行为一致）。
    3. 合并同城、同省及无省份标准名，去重后作为候选池。
    4. 候选池仍为空且允许回退时，返回全量候选。

    Args:
        source_province: 来源机构省份。
        source_city: 来源机构城市，用于同城候选优先合并。
        indexes: 标准机构候选索引。
        use_province_bucket: 是否按省份缩小候选池。
        fallback_all_when_bucket_empty: 同省候选池为空时是否回退全量。

    Returns:
        标准机构候选实体列表。
    """
    if not use_province_bucket:  # 未启用分桶则全量匹配
        return indexes.entries

    province = (source_province or "").strip()
    if not province:  # 来源无省信息时不做地理收窄
        return indexes.entries

    city = (source_city or "").strip()
    same_city = indexes.entries_by_province_city.get((province, city), []) if city else []
    same_province = indexes.entries_by_province.get(province, [])
    merged = _dedupe_entries([*same_city, *same_province, *indexes.entries_without_province])
    if merged:  # 同省候选非空则直接使用
        return merged
    if fallback_all_when_bucket_empty:  # 空桶回退全量，避免省字段不一致导致无法匹配
        return indexes.entries
    return []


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
    """兼容旧 Worker 调用的名称池选择函数。

    处理流程：
    1. 未启用分桶或来源无省时返回全量名称列表。
    2. 合并 ``(省, 市)`` 桶与无省份名称，去重后作为候选池。
    3. 候选池为空且允许回退时返回全量名称。

    Args:
        source_province: 来源机构省份。
        source_city: 来源机构城市。
        use_province_bucket: 是否启用地区分桶。
        standard_clean_names_all: 全量标准名称。
        standard_names_by_province_city: 旧版省市名称分桶。
        standard_names_no_province: 无省份标准名称。
        fallback_all_when_bucket_empty: 空桶时是否回退全量。

    Returns:
        用于 rapidfuzz 比对的标准名称列表。
    """
    if not use_province_bucket:
        return standard_clean_names_all

    province = (source_province or "").strip()
    if not province:
        return standard_clean_names_all

    city = (source_city or "").strip()
    names = [*standard_names_by_province_city.get((province, city), []), *standard_names_no_province]
    result = _dedupe_texts(names)  # 合并桶内名称并去重
    if result:
        return result
    if fallback_all_when_bucket_empty:
        return standard_clean_names_all
    return []


def region_match_level(source_province: str, source_city: str, target: StandardAliasEntry) -> str:
    """计算来源机构与目标标准机构的地区匹配等级。

    处理流程：
    1. 来源或目标缺省省份时返回对应缺失等级。
    2. 跨省直接标记为 ``cross_province``。
    3. 同省且同城标记为 ``same_city``，否则为 ``same_province``。

    Args:
        source_province: 来源省份。
        source_city: 来源城市。
        target: 标准机构候选。

    Returns:
        ``same_city`` / ``same_province`` / ``source_region_missing`` /
        ``target_region_missing`` / ``cross_province`` 之一。
    """
    src_province = (source_province or "").strip()
    src_city = (source_city or "").strip()

    if not src_province:  # 来源无省，无法做地理约束
        return "source_region_missing"
    if not target.province:  # 标准机构未填省
        return "target_region_missing"
    if src_province != target.province:  # 省份不一致视为跨省
        return "cross_province"
    if src_city and target.city and src_city == target.city:  # 同省且同城
        return "same_city"
    return "same_province"


def is_alias_ambiguous(
    alias_name: str,
    source_province: str,
    indexes: StandardAliasIndexes,
) -> bool:
    """判断命中别名在当前省份约束下是否仍指向多个标准机构。

    处理流程：
    1. 按 alias 名称取出全部候选条目。
    2. 来源有省时优先只看同省候选，否则使用全量候选。
    3. 若候选对应多个不同标准机构（uid + name），则视为歧义。

    Args:
        alias_name: 命中的标准别名或 clean_name。
        source_province: 来源省份。
        indexes: 标准机构候选索引。

    Returns:
        True 表示别名无法唯一定位标准机构。
    """
    entries = indexes.alias_to_entries.get((alias_name or "").strip(), [])
    if not entries:  # 无命中别名时不算歧义
        return False

    province = (source_province or "").strip()
    scoped = [entry for entry in entries if entry.province == province] if province else []
    candidates = scoped if scoped else entries  # 有省约束时优先同省候选
    distinct_targets = {(entry.uid, entry.institution_name) for entry in candidates}
    return len(distinct_targets) > 1


def apply_cn_similarity_adjustments_with_reasons(
    base_score_01: float,
    source_name: str | None,
    target_name: str | None,
    *,
    numeric_token_markers: Sequence[str] | None = None,
    region_level: str | None = None,
    same_city_boost: float = 0.02,
    same_province_boost: float = 0.02,
    cross_province_score_cap: float = 0.86,
) -> tuple[float, list[str]]:
    """应用名称和地区一致性调整，并返回调整原因。

    处理流程：
    1. 数字标记一致性惩罚（院区号/序号不一致时降分）。
    2. 前两字前缀一致加分，不一致降分。
    3. 「中心」误匹配「中」的专项惩罚。
    4. 名称长度差异惩罚，避免短名误匹配长名。
    5. 地区一致性加分或跨省封顶。

    Args:
        base_score_01: rapidfuzz 原始相似度（0~1）。
        source_name: 来源机构清洗名。
        target_name: 目标匹配别名。
        numeric_token_markers: 中文数字标记。
        region_level: 地区匹配等级，见 ``region_match_level``。
        same_city_boost: 同城加分。
        same_province_boost: 同省加分。
        cross_province_score_cap: 跨省分数上限。

    Returns:
        ``(调整后分数, 原因列表)``。
    """
    reasons: list[str] = []
    x = max(0.0, min(1.0, base_score_01))

    # region 1. 数字标记一致性
    x, reason = _apply_numeric_consistency_penalty_with_reason(
        x,
        source_name,
        target_name,
        token_markers=numeric_token_markers,
    )
    if reason:
        reasons.append(reason)
    # endregion

    # region 2. 前缀一致性
    x, reason = _apply_prefix2_consistency_adjustment_with_reason(
        x,
        source_name,
        target_name,
        boost=0.03,
    )
    if reason:
        reasons.append(reason)
    # endregion

    # region 3. 「中心」误匹配惩罚
    x, reason = _apply_center_phrase_penalty_with_reason(x, source_name, target_name)
    if reason:
        reasons.append(reason)
    # endregion

    # region 4. 名称长度差异惩罚
    x, reason = _apply_length_difference_penalty_with_reason(x, source_name, target_name)
    if reason:
        reasons.append(reason)
    # endregion

    # region 5. 地区一致性加分或封顶
    x, reason = _apply_region_consistency_adjustment_with_reason(
        x,
        region_level=region_level,
        same_city_boost=same_city_boost,
        same_province_boost=same_province_boost,
        cross_province_score_cap=cross_province_score_cap,
    )
    if reason:
        reasons.append(reason)
    # endregion

    result = max(0.0, min(1.0, x))
    return result, reasons


def apply_cn_similarity_adjustments(
    base_score_01: float,
    source_name: str | None,
    target_name: str | None,
    *,
    numeric_token_markers: Sequence[str] | None = None,
) -> float:
    """兼容旧调用，仅返回调整后的相似度分数。

    Args:
        base_score_01: 基础相似度分数（0~1）。
        source_name: 来源名称。
        target_name: 目标名称。
        numeric_token_markers: 数字语义标记（如 一/二/三）。

    Returns:
        调整后的分数（0~1）。
    """
    score, _ = apply_cn_similarity_adjustments_with_reasons(
        base_score_01,
        source_name,
        target_name,
        numeric_token_markers=numeric_token_markers,
    )
    return score


def normalize_min_similarity_threshold(v: float) -> float:
    """归一化相似度阈值为 0.0~1.0。

    约定：
    - ``v <= 0``：视为 0.0（不过滤）。
    - ``0 < v <= 1``：直接使用。
    - ``v > 1``：兼容百分制（如 80 表示 0.8）。

    Args:
        v: 原始阈值配置。

    Returns:
        归一化后的阈值（0.0~1.0）。
    """
    x = v
    if x <= 0:  # 0 或负数表示不过滤
        return 0.0
    if x > 1.0:
        x = x / 100.0  # 百分制转 0~1
    if x < 0.0:
        return 0.0
    if x > 1.0:
        return 1.0
    return x


def extract_numbers(
    text: str | None,
    token_markers: Sequence[str] | None = None,
) -> list[str]:
    """提取字符串中的阿拉伯数字与中文数字标记。

    处理流程：
    1. 提取所有阿拉伯数字片段。
    2. 按配置的中文数字标记（如 一/二/三）追加匹配结果。
    3. 按出现顺序排序后返回。

    Args:
        text: 输入文本；为 None 时按空字符串处理。
        token_markers: 额外标记数组；为 None 时仅提取阿拉伯数字。

    Returns:
        按出现顺序排列的数字/标记列表。
    """
    s = (text or "").strip()
    if not s:
        return []

    # region 1. 提取阿拉伯数字
    hits: list[tuple[int, str]] = [(m.start(), m.group(0)) for m in re.finditer(r"\d+", s)]
    # endregion

    # region 2. 提取中文数字语义标记
    if token_markers:
        markers = [x.strip() for x in token_markers if x.strip()]
        if markers:
            markers = sorted(set(markers), key=len, reverse=True)  # 长标记优先，避免「十」吞「十一」
            marker_pattern = "|".join(re.escape(marker) for marker in markers)
            for match in re.finditer(marker_pattern, s):
                hits.append((match.start(), match.group(0)))
    # endregion

    # region 3. 按出现顺序输出
    hits.sort(key=lambda item: item[0])
    result = [token for _, token in hits]
    # endregion

    return result


def _standard_row_base(row: Mapping[str, object]) -> dict[str, str]:
    """提取标准机构候选基础字段。

    Args:
        row: 标准机构 ORM/Repository 行字典。

    Returns:
        含 uid、institution_name、standard_clean_name 及地区字段的字典。
    """
    return {
        "uid": str(row.get("uid") or "").strip(),
        "institution_name": str(row.get("name") or "").strip(),
        "standard_clean_name": str(row.get("clean_name") or "").strip(),
        "country": str(row.get("country") or "").strip(),
        "province": str(row.get("province") or "").strip(),
        "city": str(row.get("city") or "").strip(),
        "district": str(row.get("district") or "").strip(),
        "address": str(row.get("address") or "").strip(),
    }


def _iter_standard_alias_names(row: Mapping[str, object]) -> list[tuple[str, str]]:
    """展开标准机构 clean_name、name 与 aliases JSON。

    Args:
        row: 标准机构记录。

    Returns:
        ``(匹配名称, 来源类型)`` 列表；来源类型为 clean_name/name/alias。
    """
    result: list[tuple[str, str]] = []

    for field_name, alias_type in (("clean_name", "clean_name"), ("name", "name")):
        value = str(row.get(field_name) or "").strip()
        if value:
            result.append((value, alias_type))

    aliases_raw = str(row.get("aliases") or "").strip()
    if not aliases_raw:  # 无 aliases 时仅返回 clean_name/name
        return _dedupe_alias_pairs(result)

    try:
        parsed = json.loads(aliases_raw)
    except Exception:
        return _dedupe_alias_pairs(result)  # JSON 解析失败则忽略 aliases

    if not isinstance(parsed, list):
        return _dedupe_alias_pairs(result)

    for item in parsed:
        if not isinstance(item, str):  # 只接受字符串别名
            continue
        alias = item.strip()
        if alias:
            result.append((alias, "alias"))

    return _dedupe_alias_pairs(result)


def _dedupe_alias_pairs(items: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """对 ``(alias_name, alias_type)`` 对去重保序。

    Args:
        items: alias/type 对列表。

    Returns:
        去重后的 alias/type 对列表。
    """
    seen: set[tuple[str, str]] = set()
    result: list[tuple[str, str]] = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def _dedupe_entries(entries: Sequence[StandardAliasEntry]) -> list[StandardAliasEntry]:
    """对标准候选实体去重保序。

    Args:
        entries: 候选实体列表。

    Returns:
        按 ``(uid, alias_name, alias_type)`` 去重后的候选列表。
    """
    seen: set[tuple[str, str, str]] = set()
    result: list[StandardAliasEntry] = []
    for entry in entries:
        key = (entry.uid, entry.alias_name, entry.alias_type)
        if key in seen:
            continue
        seen.add(key)
        result.append(entry)
    return result


def _dedupe_texts(items: Sequence[str]) -> list[str]:
    """字符串去重保序。

    Args:
        items: 字符串序列。

    Returns:
        trim 后去重的字符串列表。
    """
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        value = (item or "").strip()
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def _apply_numeric_consistency_penalty_with_reason(
    base_score_01: float,
    source_name: str | None,
    target_name: str | None,
    *,
    token_markers: Sequence[str] | None = None,
) -> tuple[float, str | None]:
    """按数字一致性对基础相似度施加惩罚。

    规则：
    - 源和目标都不含数字：不惩罚。
    - 两侧都含数字且集合不同：强惩罚（×0.35）。
    - 仅一侧含数字：中惩罚（×0.60）。

    Args:
        base_score_01: 基础相似度分数（0~1）。
        source_name: 来源名称。
        target_name: 目标名称。
        token_markers: 中文数字语义标记。

    Returns:
        ``(惩罚后分数, 原因)``；无惩罚时原因为 None。
    """
    x = max(0.0, min(1.0, base_score_01))
    src_nums = extract_numbers(source_name, token_markers=token_markers)
    tgt_nums = extract_numbers(target_name, token_markers=token_markers)

    if not src_nums and not tgt_nums:  # 两侧均无数字标记
        return x, None
    if src_nums and tgt_nums:
        if set(src_nums) == set(tgt_nums):  # 数字集合一致不惩罚
            return x, None
        return max(0.0, min(1.0, x * 0.35)), "数字标记不一致"
    return max(0.0, min(1.0, x * 0.60)), "仅一侧包含数字标记"


def _apply_prefix2_consistency_adjustment_with_reason(
    base_score_01: float,
    source_name: str | None,
    target_name: str | None,
    *,
    prefix_len: int = 2,
    boost: float = 0.03,
    mismatch_multiplier: float = 0.90,
) -> tuple[float, str | None]:
    """按前两字前缀一致性对相似度加减分。

    Args:
        base_score_01: 基础相似度分数（0~1）。
        source_name: 来源名称。
        target_name: 目标名称。
        prefix_len: 前缀长度。
        boost: 一致时的加分值。
        mismatch_multiplier: 不一致时的乘数。

    Returns:
        ``(调整后分数, 原因)``；名称过短无法比较时原因为 None。
    """
    x = max(0.0, min(1.0, base_score_01))
    if prefix_len <= 0:
        return x, None

    source = (source_name or "").strip()
    target = (target_name or "").strip()
    if len(source) < prefix_len or len(target) < prefix_len:  # 名称过短不做前缀比较
        return x, None

    if source[:prefix_len] == target[:prefix_len]:
        return max(0.0, min(1.0, x + boost)), "前缀一致加分"
    return max(0.0, min(1.0, x * mismatch_multiplier)), "前缀不一致降分"


def _apply_center_phrase_penalty_with_reason(
    base_score_01: float,
    source_name: str | None,
    target_name: str | None,
    *,
    penalty_multiplier: float = 0.85,
) -> tuple[float, str | None]:
    """针对「中心」被误匹配为「中」的情况施加惩罚。

    触发条件：来源含「中心」、目标不含「中心」但含「中」。

    Args:
        base_score_01: 基础相似度分数（0~1）。
        source_name: 来源名称。
        target_name: 目标名称。
        penalty_multiplier: 触发时的乘数。

    Returns:
        ``(惩罚后分数, 原因)``；未触发时原因为 None。
    """
    x = max(0.0, min(1.0, base_score_01))
    source = (source_name or "").strip()
    target = (target_name or "").strip()

    if not source or not target:
        return x, None
    if "中心" in source and "中心" not in target and "中" in target:
        return max(0.0, min(1.0, x * penalty_multiplier)), "中心词缺失惩罚"
    return x, None


def _apply_length_difference_penalty_with_reason(
    base_score_01: float,
    source_name: str | None,
    target_name: str | None,
) -> tuple[float, str | None]:
    """按名称长度差异惩罚短名误匹配长名。

    Args:
        base_score_01: 基础相似度分数（0~1）。
        source_name: 来源名称。
        target_name: 目标名称。

    Returns:
        ``(惩罚后分数, 原因)``；长度比正常时原因为 None。
    """
    x = max(0.0, min(1.0, base_score_01))
    source = (source_name or "").strip()
    target = (target_name or "").strip()

    if not source or not target:
        return x, None

    length_ratio = min(len(source), len(target)) / max(len(source), len(target))
    if length_ratio < 0.50:  # 长度差超过一半，强惩罚
        return max(0.0, min(1.0, x * 0.75)), "名称长度差异过大"
    if length_ratio < 0.70:  # 长度差较大，中等惩罚
        return max(0.0, min(1.0, x * 0.85)), "名称长度差异较大"
    return x, None


def _apply_region_consistency_adjustment_with_reason(
    base_score_01: float,
    *,
    region_level: str | None,
    same_city_boost: float,
    same_province_boost: float,
    cross_province_score_cap: float,
) -> tuple[float, str | None]:
    """按地区匹配等级对相似度加分或封顶。

    Args:
        base_score_01: 基础相似度分数（0~1）。
        region_level: 地区匹配等级。
        same_city_boost: 同城加分。
        same_province_boost: 同省加分。
        cross_province_score_cap: 跨省分数上限。

    Returns:
        ``(调整后分数, 原因)``；无调整时原因为 None。
    """
    x = max(0.0, min(1.0, base_score_01))

    if region_level == "same_city":
        return max(0.0, min(1.0, x + same_city_boost)), "同城加分"
    if region_level == "same_province":
        return max(0.0, min(1.0, x + same_province_boost)), "同省加分"
    if region_level == "cross_province" and x > cross_province_score_cap:  # 跨省匹配封顶
        return cross_province_score_cap, "跨省分数封顶"
    return x, None
