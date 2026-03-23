"""相似度计算辅助函数。"""

from __future__ import annotations

import re
from typing import Sequence

DEFAULT_NUMERIC_TOKEN_MARKERS = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十"]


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

