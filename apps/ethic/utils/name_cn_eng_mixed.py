"""中英混合伦理委员会名称清洗（cn_eng_mixed_cleansing worker 专用）。

基于 ``trials_ethic_committee_approval`` 表 ``category=cn_eng_mixed`` 约 3700 条
``clean_name`` 样本归纳规则，目标是从伦理批件/委员会全称中提取**受托机构主体名称**
（医院、中心、研究所、疾控中心等），去掉伦理后缀、试验题目噪声与英文说明。

对外仅暴露 ``clean_cn_eng_mixed_name``；其余 ``_`` 前缀函数为单步规则，供审查与单测。

清洗策略概览（中文路径）:
    1. 识别试验题目 / 十六进制乱码 → 返回空串
    2. 修复断裂关键词（``医 院``、``伦 理`` 等）
    3. 去首部编号乱码、伦理/试验后缀与中间业务噪声
    4. 去尾部英文与括号说明，按空格选取机构片段
    5. 在括号外按锚点截断（医院 > 疾控中心 > 中心 > 研究所 …）
    6. 数字 / ``o`` 规范化与最终空白折叠

典型输入形态（normalize 后）:
    - ``河南(郑州)中汇心血管病医院伦理委员会`` → ``河南(郑州)中汇心血管病医院``
    - ``上海市东方医院药物 器械临床试验伦理委员会`` → ``上海市东方医院``
    - ``国家癌症中心 中国医学科学院北京协和医学院肿瘤医院伦理委员会``
      → ``中国医学科学院北京协和医学院肿瘤医院``
    - ``湖北省疾病预防控制中心(湖北省预防医学科学院)伦理委员会``
      → ``湖北省疾病预防控制中心(湖北省预防医学科学院)``
    - ``一项评价…多中心随机双盲…临床试验``（误分类试验题目）→ ``""``
"""

from __future__ import annotations

import re

from common.str_utils import collapse_whitespace

# 是否含 CJK 汉字（含扩展区），用于中英文路径分流
_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U0002ebef]")
# 连续拉丁字母块，用于纯英文伦理名与乱码判定
_ASCII_LETTERS_RE = re.compile(r"[A-Za-z]+")
# 连续 2 位及以上阿拉伯数字，逐位转中文数字
_MULTI_ASCII_DIGITS_RE = re.compile(r"[0-9]{2,}")
_TRAILING_PAREN_SUFFIX_RE = re.compile(r"\s*[\(（][^\(（\)）]*[\)）]\s*$")
_BRACKET_WRAPPED_RE = re.compile(r"^[\(（].*[\)）]$")
_HEX_GARBAGE_RE = re.compile(r"(?:[0-9a-f]{2}\s){8,}", re.IGNORECASE)
_ZERO_LIKE_O = "oο"
_MULTI_O_RE = re.compile(r"[oο]{2,}")
_ISOLATED_O_RE = re.compile(rf"(?<![a-zA-Z{_ZERO_LIKE_O}])[oο](?![a-zA-Z{_ZERO_LIKE_O}])")
_ISOLATED_ASCII_DIGIT_RE = re.compile(r"(?<![0-9])([0-9])(?![0-9])")

_DIGIT_TO_CN: dict[str, str] = {
    "0": "〇",
    "1": "一",
    "2": "二",
    "3": "三",
    "4": "四",
    "5": "五",
    "6": "六",
    "7": "七",
    "8": "八",
    "9": "九",
}

# 机构主体锚点（用于分段选取与试验题目识别）
_INSTITUTION_MARKERS: tuple[str, ...] = (
    "医院",
    "中心",
    "研究所",
    "卫生院",
    "保健院",
    "疾控中心",
    "疾病预防控制中心",
    "防治所",
    "研究院",
    "医科大学",
    "大学",
    "学院",
)

# 误归入 cn_eng_mixed 的临床试验题目常见开头
_TRIAL_TITLE_PREFIXES: tuple[str, ...] = (
    "一项",
    "评价",
    "评估",
    "比较",
    "关于",
    "在健康",
    "对中国",
    "在中国",
    "单中心",
    "多中心",
    "随机",
    "双盲",
    "人体",
    "注射用",
    "重组",
    "清毒",
    "噻托",
    "磷酸",
    "厄贝",
    "他达拉",
    "布洛芬",
    "盐酸",
    "吲哚",
    "吲达帕胺",
    "评估受试",
    "对3月龄",
)

# 伦理/试验/批件噪声后缀（按长度降序，避免短词误伤）
_ETHIC_NOISE_SUFFIXES: tuple[str, ...] = (
    "药物 医疗器械临床试验伦理审查委员会",
    "药物 器械与新技术伦理委员会",
    "药物 器械临床研究伦理审查委员会",
    "药物 器械临床试验伦理委员会",
    "药物(器械)临床试验伦理委员会",
    "药物 器械和医疗新技术伦理委员会",
    "临床药品 设备和医疗新技术伦理委员会",
    "临床药品 器械和医疗新技术伦理委员会",
    "临床药物 器械和医疗新技术伦理委员会",
    "生物医学研究伦理审查委员会",
    "医疗器械临床试验伦理审查委员会",
    "药物(器械)临床试验伦理委员会",
    "临床试验伦理审查委员会",
    "药物临床试验伦理委员会",
    "医学伦理审查委员会",
    "临床研究伦理委员会",
    "伦理审查委员会",
    "临床试验伦理委员会",
    "医学伦理委员会",
    "生命科学伦理委员会",
    "科技伦理委员会",
    "科技伦理审查委员会",
    "独立伦理委员会",
    "伦理委员会",
    "伦理专业委员",
    "伦理审查批件",
    "伦理审查意见通知",
    "伦理会审查初审意见",
    "伦理审查批准件",
    "伦理审查意见",
    "临床试验伦理审查",
    "i期临床研究中心",
    "I期临床研究中心",
    "gcp伦理委员会",
    "GCP伦理委员会",
    "国家抗肿瘤药gcp中心",
    "药物 医疗器械临床试验",
    "药物 器械临床试验",
    "药物(器械)临床试验",
    "药物临床试验",
    "医疗器械临床试验",
    "临床试验",
    "医学伦理",
    "组长单位",
    "修正案",
    "审批表",
    "批件号",
)

# 机构名与伦理后缀之间的试验/业务噪声（替换为空格）
_MIDDLE_TRIAL_NOISE: tuple[str, ...] = (
    "药物 器械",
    "药物(器械)",
    "药物 医疗器械",
    "临床药品 设备",
    "临床药品 器械",
    "临床药物 器械",
    "药物 器械与新技术",
    "科技伦理",
)


def _has_cjk(text: str) -> bool:
    """判断文本是否含 CJK 汉字。

    示例:
        - ``"复旦大学附属肿瘤医院"`` -> ``True``
        - ``"neelima hospital ethics committee"`` -> ``False``

    Args:
        text: 待检测字符串。

    Returns:
        含至少一个 CJK 汉字时为 ``True``。
    """
    return _CJK_RE.search(text or "") is not None


def _has_institution_marker(text: str) -> bool:
    """判断文本是否含机构主体锚点关键词（宽口径，含「中心」）。

    示例:
        - ``"中山大学肿瘤防治中心伦理委员会"`` -> ``True``
        - ``"评价百灵安神片…多中心临床研究"`` -> ``True``（含「中心」子串）

    Args:
        text: 待检测字符串。

    Returns:
        命中 ``_INSTITUTION_MARKERS`` 任一项时为 ``True``。
    """
    return any(marker in text for marker in _INSTITUTION_MARKERS)


def _has_institution_anchor(text: str) -> bool:
    """判断文本是否像机构名称（排除试验题目里的「多中心/单中心」误命中）。

    示例:
        - ``"多中心随机双盲临床试验"`` -> ``False``
        - ``"国家癌症中心"`` -> ``True``
        - ``"华中科技大学"`` -> ``True``

    Args:
        text: 待检测字符串。

    Returns:
        含医院/大学/研究所等强锚点，或去掉多中心/单中心后仍含「中心」时为 ``True``。
    """
    if any(
        marker in text
        for marker in (
            "医院",
            "研究所",
            "卫生院",
            "保健院",
            "疾控中心",
            "疾病预防控制中心",
            "防治所",
            "研究院",
            "医科大学",
            "大学",
            "学院",
        )
    ):
        return True
    normalized = text.replace("多中心", "").replace("单中心", "")
    return "中心" in normalized


def _is_trial_title_or_garbage(text: str) -> bool:
    """识别误分类的试验题目、十六进制乱码或纯英文伦理组织名。

    示例:
        - ``"评价…多中心随机双盲…临床试验"`` -> ``True``
        - ``"e6 b5 99 e6 b1 9f …"`` -> ``True``
        - ``"河南(郑州)中汇心血管病医院伦理委员会"`` -> ``False``
        - ``"人纤维蛋白原(fch)治疗…多中心临床研究"`` -> ``True``

    Args:
        text: 原始 ``clean_name``（尚未逐步清洗）。

    Returns:
        应整行丢弃（``clean_cn_eng_mixed_name`` 返回 ``""``）时为 ``True``。
    """
    working = collapse_whitespace(text)
    if not working:
        return True
    if _HEX_GARBAGE_RE.search(working):
        return True
    if any(working.startswith(prefix) for prefix in _TRIAL_TITLE_PREFIXES):
        return True
    if not _has_cjk(working):
        latin = len(_ASCII_LETTERS_RE.findall(working))
        return latin >= 8
    if not _has_institution_anchor(working) and len(working) > 24:
        return True
    if "临床试验" in working and not _has_institution_anchor(working):
        return True
    trial_body_markers = (
        "生物等效",
        "有效性",
        "安全性",
        "药代动力学",
        "临床研究方案",
        "临床研究",
        "多中心研究",
        "多中心临床",
        "治疗",
        "注射液",
        "胶囊",
        "片剂",
        "iii期",
        "ii期",
        "ib期",
    )
    if any(marker in working for marker in trial_body_markers) and "伦理委员会" not in working:
        if not _has_institution_anchor(working):
            return True
    return False


def _normalize_broken_cn_keywords(text: str) -> str:
    """修复中文机构关键词被空格断开的情况。

    示例:
        - ``"复旦大学附属肿瘤医 院医学伦理委员会"`` -> ``"复旦大学附属肿瘤医院医学伦理委员会"``
        - ``"江苏省疾病预防控制中心伦 理审查委员会"`` -> ``"江苏省疾病预防控制中心伦理审查委员会"``

    Args:
        text: 待处理字符串。

    Returns:
        合并断裂关键词后的文本。
    """
    result = text
    for pattern, repl in (
        (r"医\s+院", "医院"),
        (r"中\s+心", "中心"),
        (r"伦\s+理", "伦理"),
        (r"肿\s+瘤", "肿瘤"),
        (r"医\s+学", "医学"),
    ):
        result = re.sub(pattern, repl, result)
    return result


def _strip_leading_non_cjk_prefix(text: str) -> str:
    """去掉首部非中文编号/乱码前缀。

    示例:
        - ``"1上海市公共卫生临床中心医学伦理委员会"`` -> ``"上海市公共卫生临床中心医学伦理委员会"``
        - ``"rt51cn03 北京大学人民医院最新伦理批件"`` -> ``"北京大学人民医院最新伦理批件"``

    Args:
        text: 待处理字符串。

    Returns:
        从首个 CJK 汉字起保留的片段；无汉字时原样返回。
    """
    match = _CJK_RE.search(text)
    if match and match.start() > 0:
        return text[match.start() :].strip()
    return text


def _strip_ethic_noise_suffixes(text: str) -> str:
    """将伦理委员会、临床试验、批件类后缀替换为空格。

    按 ``_ETHIC_NOISE_SUFFIXES`` 长度降序替换，避免短词误伤长后缀。

    示例:
        - ``"中日友好医院药物临床试验伦理委员会"`` -> ``"中日友好医院 "``
        - ``"河南省肿瘤医院医学伦理委员会 修正案"`` -> ``"河南省肿瘤医院 "``

    Args:
        text: 待处理字符串。

    Returns:
        去掉已知伦理/试验后缀后的文本（可能含多余空白）。
    """
    result = text
    for suffix in _ETHIC_NOISE_SUFFIXES:
        result = result.replace(suffix, " ")
    return result


def _strip_middle_trial_noise(text: str) -> str:
    """去掉机构名与伦理后缀之间的试验业务噪声。

    示例:
        - ``"上海市东方医院药物 器械临床试验"`` -> ``"上海市东方医院 临床试验"``
        - ``"南京市第二医院科技伦理委员会"`` -> ``"南京市第二医院 委员会"``

    Args:
        text: 待处理字符串。

    Returns:
        去掉 ``_MIDDLE_TRIAL_NOISE`` 匹配片段后的文本。
    """
    result = text
    for noise in _MIDDLE_TRIAL_NOISE:
        result = result.replace(noise, " ")
    return result


def _strip_trailing_paren_suffix(text: str) -> str:
    """去掉末尾完整括号说明（如分院、科室、缩写）。

    示例:
        - ``"复旦大学附属肿瘤医院(组长单位伦理委员会)"`` -> ``"复旦大学附属肿瘤医院"``
        - ``"华中科技大学药物临床试验伦理委员会(肿瘤科)"`` -> ``"华中科技大学药物临床试验伦理委员会"``

    Args:
        text: 待处理字符串。

    Returns:
        去掉尾部 ``(...)`` / ``（…）`` 后的文本。
    """
    return _TRAILING_PAREN_SUFFIX_RE.sub("", text).strip()


def _strip_trailing_english_after_cjk(text: str) -> str:
    """保留最后一个汉字及其之前的片段，丢弃尾部英文说明。

    示例:
        - ``"首都医科大学附属北京佑安医院 ethics committee of beijing …"``
          -> ``"首都医科大学附属北京佑安医院"``
        - ``"中山大学肿瘤防治中心 sun yat sen university cancer center"``
          -> ``"中山大学肿瘤防治中心"``

    Args:
        text: 待处理字符串。

    Returns:
        无 CJK 时原样返回；否则截断到最后一个汉字（含）。
    """
    if not _has_cjk(text):
        return text
    last_cjk = -1
    for idx, ch in enumerate(text):
        if _CJK_RE.match(ch):
            last_cjk = idx
    if last_cjk >= 0:
        return text[: last_cjk + 1].strip()
    return text


def _pick_institution_segment(text: str) -> str:
    """按空白拆分，优先选取含医院/中心/研究所的片段。

    优先级: 医院 > 研究所 > 中心；跳过整段被括号包裹的片段。

    示例:
        - ``"国家癌症中心 中国医学科学院北京协和医学院肿瘤医院伦理委员会"``
          -> ``"中国医学科学院北京协和医学院肿瘤医院伦理委员会"``
        - ``"四川省医学科学院 四川省人民医院药物临床试验伦理委员会"``
          -> ``"四川省人民医院药物临床试验伦理委员会"``
        - ``"湖南省中医院 湖南中医药大学第一附属医院伦理委员会"``
          -> ``"湖南中医药大学第一附属医院伦理委员会"``

    Args:
        text: 待处理字符串。

    Returns:
        最像宿主机构主体的空格分段；无分段时原样返回。
    """
    parts = text.split()
    if not parts:
        return text

    plain_parts = [part for part in parts if not _BRACKET_WRAPPED_RE.fullmatch(part)]
    candidates = plain_parts or parts

    for part in candidates:
        if "医院" in part:
            return part
    for part in candidates:
        if "研究所" in part:
            return part
    for part in candidates:
        if "中心" in part:
            return part
    return candidates[0]


def _truncate_before_anchor_outside_parens(text: str, anchor: str) -> str:
    """在括号外查找锚点词并截断保留锚点及之前内容。

    若锚点仅出现在括号内（如 ``防治所(人民医院)``），则保留括号前主名称。

    示例:
        - ``"湖南省血吸虫病防治所(湖南省第三人民医院)伦理委员会"``
          -> ``"湖南省血吸虫病防治所"``
        - ``"上海市东方医院(同济大学附属东方医院)医学伦理委员会"``
          -> ``"上海市东方医院"``
        - ``"南京医科大学第一附属医院(江苏省人民医院)伦理委员会"``
          -> ``"南京医科大学第一附属医院"``

    Args:
        text: 待处理字符串。
        anchor: 机构锚点词（如 ``"医院"``、``"中心"``）。

    Returns:
        截断到括号外首个锚点（含锚点）的片段。
    """
    if anchor not in text:
        return text

    depth = 0
    for idx in range(len(text) - len(anchor) + 1):
        ch = text[idx]
        if ch in "(（":
            depth += 1
        elif ch in ")）":
            depth = max(0, depth - 1)
        if depth == 0 and text[idx : idx + len(anchor)] == anchor:
            return text[: idx + len(anchor)].rstrip()

    main = re.split(r"[\(（]", text, maxsplit=1)[0].strip()
    if main and anchor in main:
        head, _, _ = main.partition(anchor)
        return f"{head}{anchor}"
    return main or text


def _truncate_institution_anchor(text: str) -> str:
    """按机构锚点优先级截断：医院 > 疾控中心 > 中心 > 研究所 > 卫生院/保健院/防治所。

    示例:
        - ``"上海市东方医院(同济大学附属东方医院)医学伦理"`` -> ``"上海市东方医院"``
        - ``"湖北省疾病预防控制中心(湖北省预防医学科学院)"`` -> ``"湖北省疾病预防控制中心"``
        - ``"中南大学临床药理研究所 医学伦理"`` -> ``"中南大学临床药理研究所"``

    Args:
        text: 待处理字符串。

    Returns:
        截断到首个命中锚点（含锚点）的机构主体名。
    """
    if "医院" in text:
        return _truncate_before_anchor_outside_parens(text, "医院")
    for anchor in ("疾病预防控制中心", "疾控中心", "中心", "研究所", "卫生院", "保健院", "防治所"):
        if anchor in text:
            return _truncate_before_anchor_outside_parens(text, anchor)
    return text


def _strip_orphan_opening_paren(text: str) -> str:
    """仅有左括号无右括号时，按左括号截断取前面部分。

    示例:
        - ``"北京协和医院(分院"`` -> ``"北京协和医院"``
        - ``"北京协和医院(分院)"`` -> ``"北京协和医院(分院)"``（有成对括号，不变）

    Args:
        text: 待处理字符串。

    Returns:
        截断到首个未闭合左括号之前；无孤括号时原样返回。
    """
    if "(" in text and ")" not in text:
        return text.split("(", 1)[0].strip()
    if "（" in text and "）" not in text:
        return text.split("（", 1)[0].strip()
    return text


def _strip_orphan_closing_paren(text: str) -> str:
    """仅有右括号无左括号时，按右括号截断取前面部分。

    示例:
        - ``"山西省中医院)"`` -> ``"山西省中医院"``
        - ``"北京协和医院(分院)"`` -> ``"北京协和医院(分院)"``（有成对括号，不变）

    Args:
        text: 待处理字符串。

    Returns:
        截断到首个孤右括号之前；无孤括号时原样返回。
    """
    if text.endswith(")") and "(" not in text:
        return text.split(")", 1)[0].strip()
    if text.endswith("）") and "（" not in text:
        return text.split("）", 1)[0].strip()
    return text


def _truncate_by_comma(text: str) -> str:
    """按半角逗号拆分，取前半部分。

    示例:
        - ``"北京协和医院,东院"`` -> ``"北京协和医院"``
        - ``"北京协和医院"`` -> ``"北京协和医院"``

    Args:
        text: 待处理字符串。

    Returns:
        第一个逗号前的片段；无逗号时原样返回。
    """
    idx = text.find(",")
    if idx == -1:
        return text
    return text[:idx].rstrip()


def _convert_multi_digits_to_chinese(text: str) -> str:
    """连续 2 位及以上 ASCII 数字逐位转中文（0 → 〇）。

    示例:
        - ``"中国人民解放军307医院"`` -> ``"中国人民解放军三〇七医院"``
        - ``"解放军81医院"`` -> ``"解放军八一医院"``

    Args:
        text: 待处理字符串。

    Returns:
        数字串替换后的文本。
    """

    def _replace(match: re.Match[str]) -> str:
        return "".join(_DIGIT_TO_CN.get(ch, ch) for ch in match.group(0))

    return _MULTI_ASCII_DIGITS_RE.sub(_replace, text)


def _convert_isolated_ascii_digit_to_chinese(text: str) -> str:
    """孤立 ASCII 数字逐位转中文。

    示例:
        - ``"第7医学中心"`` -> ``"第七医学中心"``
        - ``"10医院"`` -> ``"10医院"``（连续数字由上一规则处理）

    Args:
        text: 待处理字符串。

    Returns:
        孤立数字替换后的文本。
    """

    def _replace(match: re.Match[str]) -> str:
        return _DIGIT_TO_CN.get(match.group(1), match.group(1))

    return _ISOLATED_ASCII_DIGIT_RE.sub(_replace, text)


def _convert_multi_o_to_zero(text: str) -> str:
    """连续 2 个及以上 o/ο 转为 〇。

    示例:
        - ``"第九oo医院"`` -> ``"第九〇〇医院"``
        - ``"第三o七医院"`` -> ``"第三o七医院"``（单个 o 由孤立规则处理）

    Args:
        text: 待处理字符串。

    Returns:
        连续 o 替换后的文本。
    """

    def _replace(match: re.Match[str]) -> str:
        return "〇" * len(match.group(0))

    return _MULTI_O_RE.sub(_replace, text)


def _convert_isolated_o_to_zero(text: str) -> str:
    """孤立 o/ο 转为 〇（如 ``第三o七医院``）。

    示例:
        - ``"中国人民解放军第三o七医院"`` -> ``"中国人民解放军第三〇七医院"``
        - ``"no"`` -> ``"no"``（o 两侧为字母，不替换）

    Args:
        text: 待处理字符串。

    Returns:
        孤立 o/ο 替换后的文本。
    """
    return _ISOLATED_O_RE.sub("〇", text)


def _strip_leading_latin_prefix(text: str) -> str:
    """去掉以拉丁字母开头的噪声前缀，保留其后中文机构名。

    示例:
        - ``"hospital马偕纪念医院"`` -> ``"马偕纪念医院"``
        - ``"l北京协和医院"`` -> ``"北京协和医院"``
        - ``"北京协和医院"`` -> ``"北京协和医院"``（非字母开头，不变）

    Args:
        text: 待处理字符串。

    Returns:
        去掉起始连续拉丁字母后的片段；去掉后为空则保留原文。
    """
    if not text or not text[0].isascii() or not text[0].isalpha():
        return text
    match = re.match(r"[a-zA-Z]+", text)
    if not match:
        return text
    remainder = text[match.end() :].strip()
    return remainder if remainder else text


def _clean_english_ethic_name(text: str) -> str:
    """纯英文伦理委员会名称取机构主体部分。

    在 ``ethics committee`` / ``institutional ethics`` 等分隔符前截断。

    示例:
        - ``"neelima hospital′s institutional ethics committee"`` -> ``"neelima hospital"``
        - ``"jamia hamdard institutional ethics committee (jhiec)"`` -> ``"jamia hamdard"``
        - ``"prudent independent ethics committee"`` -> ``"prudent independent"``

    Args:
        text: 无 CJK 的待处理字符串。

    Returns:
        提取后的英文机构名片段。
    """
    working = collapse_whitespace(text)
    lower = working.lower()
    for sep in (
        " institutional ethics",
        " institutional review",
        " ethics committee",
        " ethics review",
        " independent ethics",
        " irb",
        " iec",
    ):
        pos = lower.find(sep)
        if pos > 0:
            return working[:pos].strip(" '′,.")
    if "(" in working:
        return working.split("(", 1)[0].strip()
    return working


def clean_cn_eng_mixed_name(text: str | None) -> str:
    """中英混合伦理委员会名称清洗统一入口。

    处理顺序（中文路径）:
        1. 折叠空白；试验题目/乱码 → ``""``
        2. 无汉字 → ``_clean_english_ethic_name``
        3. 修复断裂关键词、去首部乱码
        4. 去伦理/试验后缀与中间业务噪声
        5. 去尾部括号与英文，按空格选机构片段
        6. 括号外按锚点截断，处理孤括号与逗号
        7. 数字 / ``o`` 规范化，再次去伦理后缀并折叠空白

    示例:
        - ``"河南(郑州)中汇心血管病医院伦理委员会"`` -> ``"河南(郑州)中汇心血管病医院"``
        - ``"上海市东方医院药物 器械临床试验伦理委员会"`` -> ``"上海市东方医院"``
        - ``"中国人民解放军第三o七医院药物临床试验伦理委员会"`` -> ``"中国人民解放军第三〇七医院"``
        - ``"人纤维蛋白原(fch)治疗…多中心临床研究"`` -> ``""``

    Args:
        text: 待清洗的 ``clean_name``（可能为 None 或空字符串）。

    Returns:
        提取后的机构主体名称；试验题目/乱码等噪声返回空字符串。
    """
    if not text:
        return ""

    working = collapse_whitespace(text.strip())
    if not working:
        return ""

    if _is_trial_title_or_garbage(working):
        return ""

    if not _has_cjk(working):
        return _clean_english_ethic_name(working)

    # 修复断裂关键词、去首部乱码
    result = _normalize_broken_cn_keywords(working)
    # 去首部乱码
    result = _strip_leading_non_cjk_prefix(result)
    # 去伦理/试验后缀与中间业务噪声
    result = _strip_ethic_noise_suffixes(result)
    # 去中间业务噪声
    result = _strip_middle_trial_noise(result)
    # 折叠空白
    result = collapse_whitespace(result)
    # 去尾部括号与英文
    result = _strip_trailing_paren_suffix(result)
    result = _strip_trailing_english_after_cjk(result)
    # 按空格选机构片段
    result = _pick_institution_segment(result)
    # 括号外按锚点截断，处理孤括号与逗号
    result = _truncate_institution_anchor(result)
    # 括号外按锚点截断，处理孤括号与逗号
    result = _strip_trailing_paren_suffix(result)
    result = _strip_orphan_opening_paren(result)
    # 括号外按锚点截断，处理孤括号与逗号
    result = _strip_orphan_closing_paren(result)
    # 括号外按锚点截断，处理孤括号与逗号
    result = _truncate_by_comma(result)
    # 数字规范化
    result = _convert_multi_digits_to_chinese(result)
    # 连续 o 规范化
    result = _convert_multi_o_to_zero(result)
    # 孤立数字规范化
    result = _convert_isolated_ascii_digit_to_chinese(result)
    # 孤立 o 规范化
    result = _convert_isolated_o_to_zero(result)
    # 去起始连续拉丁字母
    result = _strip_leading_latin_prefix(result)
    # 去伦理/试验后缀
    result = _strip_ethic_noise_suffixes(result)
    return collapse_whitespace(result).strip()
