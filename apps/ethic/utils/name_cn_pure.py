"""纯中文伦理委员会名称清洗（cn_pure_cleansing worker 专用）。

提供纯中文伦理委员会名称的规则化清洗逻辑，供 ``5_cn_pure_cleansing`` worker 调用。

对外仅暴露 ``clean_cn_pure_name``；其余 ``_`` 前缀函数为单步规则，供审查与单测。

清洗目标: 从伦理委员会全称中提取宿主机构名称（医院/中心/大学/疾控等），
去掉伦理委员会后缀、临床试验职能尾缀与误入的试验标题。

典型输入形态:
    - ``"复旦大学附属肿瘤医院医学伦理委员会"`` -> ``"复旦大学附属肿瘤医院"``
    - ``"中山大学肿瘤防治中心伦理委员会"`` -> ``"中山大学肿瘤防治中心"``
    - ``"华中科技大学药物临床试验伦理委员会"`` -> ``"华中科技大学"``
    - ``"伦理审查批件"`` -> ``""``
"""

from __future__ import annotations

# 伦理委员会及审批文书后缀（按长度降序；由 _strip_suffixes_from_end 仅从尾部迭代剥离）
_ETHIC_SUFFIXES: tuple[str, ...] = (
    "药物临床试验药物临床试验临床科研及新技术临床科研",
    "医学伦理委员会科研与医疗新技术新项目伦理组",
    "科研伦理委员学术委员会伦理道德专门委员会",
    "医学伦理委员会疫苗临床研究分会",
    "营养与食品安全所伦理评审委员会",
    "伦理委员会药物临床研究审批件",
    "临床试验与生物医学伦理专委会",
    "生物医学研究伦理审查分委员会",
    "生物医学研究伦理分委员会",
    "科学伦理与道德审查委员会",
    "临床研究管理委员会",
    "研究伦理审查委员会批准函",
    "人体试验伦理委员会",
    "疫苗临床研究伦理审查委员会",
    "伦理管理委员会伦理学委员会",
    "伦理及人体和动物保护委员会",
    "生物医学伦理委员会办公室",
    "科技伦理委员会医学委员会",
    "生物医学科研伦理分委员会",
    "疫苗临床试验疫苗临床试验",
    "人体实验伦理管理委员会",
    "科学研究伦理审查委员会",
    "临床药理基地儿科专业组",
    "学研究伦理审查委员会",
    "药物临床试验伦理委员会",
    "药物及医疗器械临床试验伦理委员会",
    "药物和医疗器械临床试验伦理委员会",
    "药物与医疗器械临床试验伦理委员会",
    "以注册为目的的临床试验伦理审查委员会",
    "临床试验伦理审查委员会",
    "临床医学研究伦理委员会",
    "临床试验伦理专业委员会",
    "临床试验伦理分委会",
    "临床试验伦理分委员会",
    "临床试验伦理专委会",
    "人体研究伦理委员会",
    "生物医学研究伦理委员会",
    "医学科学研究伦理委员会",
    "临床科学研究伦理委员会",
    "临床药理研究伦理委员会",
    "临床研究伦理审查委员会",
    "临床研究伦理委员会",
    "临床试验伦理委员会",
    "临床试验研究伦理委员会",
    "药物临床试验伦理审查委员会",
    "药物临床试验伦理分委员会",
    "药物临床试验伦理专委会",
    "临床医学伦理审查委员会",
    "临床医学伦理委员会",
    "临床伦理审查委员会",
    "临床伦理委员会",
    "疫苗临床伦理委员会",
    "疫苗临床试验伦理委员会",
    "独立伦理委员会",
    "医学伦理审查委员会",
    "医学伦理专家委员会",
    "医学伦理委员会",
    "伦理审查委员会",
    "伦理道德专门委员会",
    "伦理道德委员会",
    "伦理与道德委员会",
    "伦理管理委员会",
    "伦理审查批准函",
    "伦理审查同意函",
    "伦理审查意见",
    "伦理审查批件",
    "伦理委员会批准函",
    "药物临床试验审批意见批件",
    "药物临床试验伦理委员会审批件",
    "临床试验伦理委员会审查批件",
    "临床试验伦理委员会伦理审查意见通知函",
    "临床试验伦理委员会伦理审查意见函",
    "临床试验与研究审批件",
    "人体试验伦理委员会初始审查批件",
    "医学伦理委员会药物临床试验审批件",
    "伦理委员会同意的伦理批件",
    "伦理委员会药物临床试验审批件",
    "人类实验对象操守委员会",
    "人类研究操守委员会",
    "伦理道德专门委员会",
    "医学伦理分委员会",
    "医学伦理分委会",
    "伦理审查小组",
    "伦理评审委员会",
    "临床试验伦理审批表",
    "审批意见批件",
    "伦理委员会中心",
    "伦理审查会",
    "伦理专委会",
    "伦理委员会",
    "伦理道德委员会",
    "医学伦理委员",
    "医学化理委员会",
    "伦理审查委员",
    "伦理会员会",
    "伦理文员会",
    "伦理委员",
    "伦理会",
    "药物临床试验委员会",
    "临床试验",
    "药物临床试验",
    "疫苗临床试验",
    "药物临床",
    "审批件",
    "批件",
)

# 伦理后缀去除后, 仍可能残留的科室/职能尾缀(仅从尾部剥离)
_FUNCTIONAL_SUFFIXES: tuple[str, ...] = (
    "药品临床研究基地",
    "药物试验机构",
    "临床医学研究",
    "临床研究所",
    "临床研究",
    "疫苗临床",
    "人体研究",
    "生物医学研究",
    "医学研究",
    "科学研究",
    "药物临床试验",
    "临床试验",
    "临床医学",
    "学术委员会",
    "临床",
    "伦理",
)

# 临床试验/研究机构功能性尾缀(长词优先, 在关键词处截断取前缀)
_CLINICAL_TRIAL_CENTER_KEYWORDS: tuple[str, ...] = (
    "国家药物临床试验机构",
    "国家药物临床研究机构",
    "药物临床试验机构",
    "药物临床研究机构",
    "国家临床试验机构",
    "国家临床研究机构",
    "临床试验机构",
    "临床研究机构",
    "药物临床试验中心",
    "药物临床研究中心",
    "临床试验中心",
    "临床研究中心",
)

# 无宿主机构特征、应清空的纯文书/占位名称
_INVALID_STANDALONE_NAMES: frozenset[str] = frozenset(
    {
        "",
        "伦理审查批件",
        "伦理审查意见",
        "伦理审查同意函",
        "伦理审查批准函",
        "伦理委员会批准函",
        "医学伦理委员会",
        "伦理审查委员会",
        "伦理委员会",
        "独立伦理委员会",
        "伦理审查会",
        "伦理会",
    }
)

# 最终校验用：判断清洗结果是否仍像机构名（宽口径关键词）
_INSTITUTION_MARKERS: tuple[str, ...] = (
    "医院",
    "中心",
    "大学",
    "学院",
    "研究所",
    "研究院",
    "疾控",
    "保健院",
    "卫生院",
    "科学院",
    "眼科",
    "肿瘤",
    "康复",
    "血液病",
    "医疗",
    "附属",
    "医科",
    "医药",
)


def remove_all_spaces(text: str) -> str:
    """去除字符串中所有空白字符（空格、制表符、换行等）。

    示例:
        - ``"复旦大学 附属 肿瘤医院"`` -> ``"复旦大学附属肿瘤医院"``
        - ``"洛阳市中心医\\n院药物临床试验伦理委员会"`` -> ``"洛阳市中心医院药物临床试验伦理委员会"``

    Args:
        text: 待处理字符串。

    Returns:
        无空白字符的连续文本；空输入返回 ``""``。
    """
    if not text:
        return ""
    return "".join(ch for ch in text if not ch.isspace())


def normalize_special_symbols(text: str) -> str:
    """将白圈「○」(U+25CB) 规范为中文数字「〇」(U+3007)。

    示例:
        - ``"解放军第○一医院"`` -> ``"解放军第〇一医院"``
        - ``"北京协和医院"`` -> ``"北京协和医院"``（无 ○，不变）

    Args:
        text: 待处理字符串。

    Returns:
        符号替换后的文本。
    """
    if not text:
        return ""
    return text.replace("○", "\u3007")


def _strip_suffixes_from_end(text: str, suffixes: tuple[str, ...]) -> str:
    """按长度降序，仅从尾部迭代剥离已知后缀。

    每次只剥离最长匹配的一项，循环直到无法再剥。

    示例:
        - ``"北京协和医院伦理委员会"`` + ``("伦理委员会", "委员会")``
          -> ``"北京协和医院"``
        - ``"华中科技大学药物临床试验伦理委员会"``
          -> 先剥 ``"药物临床试验伦理委员会"``，再剥残留职能词

    Args:
        text: 待处理字符串。
        suffixes: 后缀列表（调用方应已按长度降序排列）。

    Returns:
        去掉尾部匹配后缀后的文本。
    """
    if not text:
        return ""

    result = text
    changed = True
    while changed:
        changed = False
        for suffix in suffixes:
            if result.endswith(suffix):
                result = result[: -len(suffix)]
                changed = True
                break
    return result


def truncate_before_clinical_trial_center(text: str) -> str:
    """去除机构名称中部的临床试验/研究机构功能性后缀。

    在 ``_CLINICAL_TRIAL_CENTER_KEYWORDS`` 首次出现处截断，保留前缀机构名。

    示例:
        - ``"华中科技大学国家药物临床试验机构伦理委员会"`` -> ``"华中科技大学"``
        - ``"某某医院药物临床研究中心"`` -> ``"某某医院"``

    Args:
        text: 待处理字符串。

    Returns:
        截断到首个临床试验机构关键词之前；无关键词时原样返回。
    """
    if not text:
        return ""

    for keyword in _CLINICAL_TRIAL_CENTER_KEYWORDS:
        idx = text.find(keyword)
        if idx >= 0:
            return text[:idx]
    return text


def apply_separator_center(text: str) -> str:
    """按最后一次出现的「中心」截断，保留中心及其之前部分。

    若「中心」后紧跟医院主体（如「中心人民医院」），视为机构名整体不裁剪。
    含括号时本步跳过，交由括号步骤处理。

    示例:
        - ``"中山大学肿瘤防治中心伦理委员会"`` -> ``"中山大学肿瘤防治中心"``
        - ``"国家癌症中心中国医学科学院肿瘤医院"`` -> ``"国家癌症中心"``
        - ``"南充市中心人民医院"`` -> ``"南充市中心人民医院"``（中心+医院整体，不裁）

    Args:
        text: 待处理字符串。

    Returns:
        截断后的机构主体；不满足条件时原样返回。
    """
    if not text or "中心" not in text:
        return text
    if "(" in text or "（" in text:
        return text

    prefix, suffix = text.rsplit("中心", 1)
    if suffix.startswith(("医院", "人民医院", "中央医院", "附属医院")):
        return text
    return prefix + "中心"


def apply_separator_hospital(text: str) -> str:
    """按最后一次「医院」截断，保留医院及其之前部分。

    含「中心」或括号时本步跳过，避免误裁 ``(江苏省人民医院)`` 等别名。

    示例:
        - ``"北京协和医院东院区伦理委员会"`` -> ``"北京协和医院"``
        - ``"南京医科大学第一附属医院(江苏省人民医院)"`` -> 原样（含括号，跳过）
        - ``"中山大学肿瘤防治中心"`` -> 原样（含中心，跳过）

    Args:
        text: 待处理字符串。

    Returns:
        截断到最后一个「医院」（含）的片段；跳过时原样返回。
    """
    if not text or "医院" not in text:
        return text
    if "中心" in text or "(" in text or "（" in text:
        return text

    prefix, _suffix = text.rsplit("医院", 1)
    return prefix + "医院"


def remove_repeated_hospital_suffix(text: str) -> str:
    """去掉「完整医院名 + 短医院名」形式的重复医院尾缀。

    示例:
        - ``"四川省人民医院人民医院"`` -> ``"四川省人民医院"``
        - ``"北京协和医院"`` -> ``"北京协和医院"``（无重复，不变）

    Args:
        text: 待处理字符串。

    Returns:
        去掉重复医院尾缀后的文本。
    """
    if not text or text.count("医院") < 2:
        return text

    last_idx = text.rfind("医院")
    prev_idx = text.rfind("医院", 0, last_idx)
    if prev_idx < 0:
        return text

    prefix = text[: prev_idx + len("医院")]
    repeated_name = text[prev_idx + len("医院") : last_idx + len("医院")]
    if repeated_name and repeated_name in prefix:
        return prefix
    return text


def normalize_duplicate_hospital_token(text: str) -> str:
    """将连续的「医院医院」「中心中心」规范为单个 token。

    示例:
        - ``"肿瘤医院医院"`` -> ``"肿瘤医院"``
        - ``"肿瘤中心中心"`` -> ``"肿瘤中心"``

    Args:
        text: 待处理字符串。

    Returns:
        合并重复 token 后的文本。
    """
    if not text:
        return ""
    while "医院医院" in text:
        text = text.replace("医院医院", "医院")
    while "中心中心" in text:
        text = text.replace("中心中心", "中心")
    return text


def _strip_functional_suffixes(text: str) -> str:
    """剥离科室/职能尾缀；学院/研究所/研究院作为机构主体时不处理。

    示例:
        - ``"湖南省妇幼保健院临床医学"`` -> ``"湖南省妇幼保健院"``
        - ``"中南大学临床药理研究所"`` -> ``"中南大学临床药理研究所"``（以研究所结尾，不剥）
        - ``"华中科技大学药物临床"`` -> ``"华中科技大学"``

    Args:
        text: 待处理字符串。

    Returns:
        去掉尾部职能词后的文本。
    """
    if not text:
        return ""
    if text.endswith(("学院", "研究所", "研究院")):
        return text

    result = text
    changed = True
    while changed:
        changed = False
        for suffix in _FUNCTIONAL_SUFFIXES:
            if not result.endswith(suffix):
                continue
            if suffix in ("临床", "临床医学") and result.endswith("临床中心"):
                continue
            result = result[: -len(suffix)]
            changed = True
            break
    return result


# 嵌入机构名中间、需整段删除的伦理短语(按长度降序)
_EMBEDDED_ETHIC_PHRASES: tuple[str, ...] = (
    "临床试验伦理委员会",
    "医学伦理委员会",
    "伦理委员会",
)

# 录入噪声片段, 无论位置均删除
_NOISE_FRAGMENTS: tuple[str, ...] = (
    "医学伦理医院",
    "生物医院",
)


def _remove_embedded_ethic_phrases(text: str) -> str:
    """去除嵌在机构名中间的伦理委员会短语与录入噪声片段。

    仅删除**非尾部**的伦理短语，避免误伤正常后缀剥离逻辑。

    示例:
        - ``"德阳市临床试验伦理委员会人民医院"`` -> ``"德阳市人民医院"``
        - ``"北京协和医院医学伦理委员会"`` -> 不变（伦理短语在尾部）
        - ``"某某医学伦理医院"`` -> 去掉 ``"医学伦理医院"`` 噪声片段

    Args:
        text: 待处理字符串。

    Returns:
        去掉嵌入伦理短语后的文本。
    """
    if not text:
        return ""

    result = text
    for fragment in _NOISE_FRAGMENTS:
        result = result.replace(fragment, "", 1)
    for phrase in _EMBEDDED_ETHIC_PHRASES:
        if phrase in result and not result.endswith(phrase):
            result = result.replace(phrase, "", 1)
    return result


def truncate_at_first_parenthesis(text: str) -> str:
    """若括号内文本长度 >= 3，在第一个左括号处截断。

    用于去掉 ``(同济大学附属东方医院)`` 等别名说明，保留主机构名。

    示例:
        - ``"上海市东方医院(同济大学附属东方医院)医学伦理委员会"`` -> ``"上海市东方医院"``
        - ``"某某医院(东院)"`` -> ``"某某医院(东院)"``（括号内不足 3 字，不截）
        - ``"北京协和医院"`` -> ``"北京协和医院"``（无括号，不变）

    Args:
        text: 待处理字符串。

    Returns:
        截断到首个左括号之前，或原样返回。
    """
    if not text:
        return ""

    idx_paren = text.find("(")
    idx_full_paren = text.find("（")
    if idx_paren == -1 or (idx_full_paren != -1 and idx_full_paren < idx_paren):
        idx_paren = idx_full_paren
    if idx_paren == -1:
        return text

    idx_close = text.find(")", idx_paren + 1)
    idx_full_close = text.find("）", idx_paren + 1)
    if idx_close == -1 or (idx_full_close != -1 and idx_full_close < idx_close):
        idx_close = idx_full_close

    if idx_close != -1:
        inner = text[idx_paren + 1 : idx_close]
        if len(inner) < 3:
            return text

    return text[:idx_paren]


def _has_institution_marker(text: str) -> bool:
    """判断是否含有机构名特征关键词。

    示例:
        - ``"复旦大学附属肿瘤医院"`` -> ``True``
        - ``"伦理审查批件"`` -> ``False``
        - ``"评价某片剂的有效性和安全性"`` -> ``False``

    Args:
        text: 待检测字符串。

    Returns:
        命中 ``_INSTITUTION_MARKERS`` 任一项时为 ``True``。
    """
    return any(marker in text for marker in _INSTITUTION_MARKERS)


def _looks_like_trial_title(text: str) -> bool:
    """识别误入的试验标题等非机构名称。

    已含机构关键词时不判定为试验标题。

    示例:
        - ``"他达拉非片在健康人体空腹餐后状态下的生物等效性试验"`` -> ``True``
        - ``"复旦大学附属肿瘤医院"`` -> ``False``

    Args:
        text: 待检测字符串。

    Returns:
        疑似临床试验方案标题时为 ``True``。
    """
    if not text:
        return False
    if _has_institution_marker(text):
        return False
    trial_markers = ("受试者", "药代动力学", "片在", "胶囊", "注射液", "试验方案")
    return any(marker in text for marker in trial_markers)


def _finalize(text: str) -> str:
    """最终校验：去除尾部残留职能词，过滤无效名称与试验标题。

    示例:
        - ``"伦理审查批件"`` -> ``""``（命中无效占位名）
        - ``"华中科技大学"`` -> ``"华中科技大学"``
        - ``"某片剂在健康受试者中的药代动力学试验"`` -> ``""``

    Args:
        text: 主流程清洗后的候选机构名。

    Returns:
        通过校验的机构名；否则 ``""``。
    """
    if not text:
        return ""

    result = _strip_suffixes_from_end(text, _ETHIC_SUFFIXES)
    result = _remove_embedded_ethic_phrases(result)
    result = _strip_functional_suffixes(result)
    result = _strip_suffixes_from_end(result, _ETHIC_SUFFIXES)
    result = normalize_duplicate_hospital_token(result)

    if result in _INVALID_STANDALONE_NAMES:
        return ""
    if _looks_like_trial_title(result):
        return ""
    if not _has_institution_marker(result):
        return ""
    return result


def clean_cn_pure_name(text: str | None) -> str:
    """纯中文伦理委员会名称清洗统一入口.

    处理顺序:
    1. 去空白、规范「○」
    2. 截断临床试验/研究机构功能性尾缀
    3. 从尾部剥离伦理委员会及审批文书后缀
    4. 从尾部剥离科室/职能残留
    5. 按「中心」「医院」提取机构主体
    6. 括号截断、重复医院去重
    7. 最终校验

    示例:
        - ``"复旦大学附属肿瘤医院医学伦理委员会"`` -> ``"复旦大学附属肿瘤医院"``
        - ``"中山大学肿瘤防治中心伦理委员会"`` -> ``"中山大学肿瘤防治中心"``
        - ``"华中科技大学药物临床试验伦理委员会"`` -> ``"华中科技大学"``
        - ``"湖南省妇幼保健院临床医学伦理审查委员会"`` -> ``"湖南省妇幼保健院"``
        - ``"伦理审查批件"`` -> ``""``

    Args:
        text: 待清洗的 ``clean_name``（可能为 None 或空字符串）。

    Returns:
        提取后的机构主体名称；无效名称或试验标题返回 ``""``。
    """
    if not text:
        return ""

    result = remove_all_spaces(text.strip())
    result = normalize_special_symbols(result)
    if not result or result in _INVALID_STANDALONE_NAMES:
        return ""

    # 截断临床试验/研究机构功能性尾缀
    result = truncate_before_clinical_trial_center(result)
    # 从尾部剥离伦理委员会及审批文书后缀
    result = _strip_suffixes_from_end(result, _ETHIC_SUFFIXES)
    # 从尾部剥离科室/职能残留
    result = _remove_embedded_ethic_phrases(result)
    # 从尾部剥离科室/职能残留
    result = _strip_functional_suffixes(result)
    # 按「中心」「医院」提取机构主体
    result = apply_separator_center(result)
    # 按「医院」提取机构主体
    result = apply_separator_hospital(result)
    # 括号截断、重复医院去重
    result = truncate_at_first_parenthesis(result)
    # 重复医院去重
    result = apply_separator_hospital(result)
    # 重复医院去重
    result = remove_repeated_hospital_suffix(result)
    # 规范重复医院 token
    result = normalize_duplicate_hospital_token(result)
    # 最终校验
    return _finalize(result)
