"""统一的区域 search_keywords 构建工具函数.

封装省/市/区县等名称的关键词提取规则, 供 xzqh_mca / dmfw_mca 等模块复用.
"""

from __future__ import annotations

from typing import List, Tuple


def build_province_keywords(province_raw: str) -> Tuple[str, List[str]]:
    """拆分省份标准名和检索关键词列表.

    处理规则示例:
    - "北京市（京）" -> ("北京市", ["北京", "北京市", "京"])
    - "云南省（滇、云）" -> ("云南省", ["云南", "云南省", "滇", "云"])
    - "北京" -> ("北京", ["北京"])
    - "广西壮族自治区" -> ("广西壮族自治区", ["广西", "广西壮族自治区"])
    - "香港特别行政区" -> ("香港特别行政区", ["香港", "香港特别行政区"])
    """
    if not province_raw:
        return "", []

    text = province_raw.strip()
    if not text:
        return "", []

    # 处理全角/半角括号, 提取主名和括号内内容
    start_candidates = [i for i in (text.find("（"), text.find("(")) if i >= 0]
    end_candidates = [i for i in (text.rfind("）"), text.rfind(")")) if i >= 0]
    start = min(start_candidates) if start_candidates else -1
    end = max(end_candidates) if end_candidates else -1

    if 0 <= start < end:
        main = text[:start].strip()
        inside = text[start + 1 : end].strip()
    else:
        main = text
        inside = ""

    if not main:
        main = text

    # 步骤 2: 拆解括号内容为多个别名 (滇、云 -> ["滇", "云"])
    alias_tokens: List[str] = []
    if inside:
        normalized_inside = (
            inside.replace("、", ",")
            .replace("，", ",")
            .replace("／", ",")
            .replace("/", ",")
        )
        for part in normalized_inside.split(","):
            token = part.strip()
            if token and token not in alias_tokens:
                alias_tokens.append(token)

    # 步骤 3: 从主名中抽取核心省名（去掉“市/省/特别行政区/自治区”等后缀）
    core = ""
    if "市" in main:
        idx = main.find("市")
        head = main[:idx].strip()
        core = head or main
    elif "省" in main:
        idx = main.find("省")
        head = main[:idx].strip()
        core = head or main
    elif "特别行政区" in main:
        idx = main.find("特别行政区")
        head = main[:idx].strip()
        core = head or main
    elif "自治区" in main:
        idx = main.find("自治区")
        head = main[:idx].strip()
        base = head or main
        # “自治区”特殊: 取前 2 个中文作为常用简称, 如 "内蒙古自治区" -> "内蒙"
        core = base[:2] if len(base) >= 2 else base
    else:
        core = main

    keywords: List[str] = []
    if core and core not in keywords:
        keywords.append(core)
    if main and main not in keywords:
        keywords.append(main)

    for token in alias_tokens:
        if token not in keywords:
            keywords.append(token)

    return main, keywords


def build_prefecture_keywords(
    prefecture_raw: str,
    province_name: str,
    province_raw: str,
) -> Tuple[str, List[str]]:
    """拆分地市（prefecture）标准名和检索关键词列表.

    规则:
    - 若文本包含“自治州”:
      - 先按“自治州”分隔, 取前面的文本作为 base（如“延边朝鲜族自治州” -> “延边朝鲜族”）
      - 再从 base 取前 2 个中文作为常用简称（如“延边”）
      - 关键词包含: 简称、base、本身全称
    - 否则若文本包含“市”:
      - 按第一个“市”分隔, 取前面文本作为核心名（如“昆明市” -> “昆明”）
      - 关键词包含: 核心名、本身全称
    - 否则:
      - 仅使用原文本作为名称与关键词

    另外, 为了搜索联想效果, 会将所属省份名称一并加入关键词列表.
    """
    if not prefecture_raw:
        return "", []

    text = prefecture_raw.strip()
    if not text:
        return "", []

    main = text
    keywords: List[str] = []
    core = ""
    base_before_suffix = ""

    if "自治州" in main:
        idx = main.find("自治州")
        head = main[:idx].strip()
        base_before_suffix = head or main
        # 自治州: 取前 2 个中文作为简称
        base = base_before_suffix
        core = base[:2] if len(base) >= 2 else base
    elif "市" in main:
        idx = main.find("市")
        head = main[:idx].strip()
        core = head or main
    else:
        core = main

    if core and core not in keywords:
        keywords.append(core)
    if base_before_suffix and base_before_suffix not in keywords:
        keywords.append(base_before_suffix)
    if main and main not in keywords:
        keywords.append(main)

    # 加入省级名称, 便于按“省+市”联想
    if province_name and province_name not in keywords:
        keywords.append(province_name)
    if province_raw and province_raw != province_name and province_raw not in keywords:
        keywords.append(province_raw)

    return main, keywords


def build_district_keywords(
    district_raw: str,
    city_name: str,
    province_name: str,
    province_raw: str,
) -> Tuple[str, List[str]]:
    """拆分区/县级名称和检索关键词列表.

    规则优先级:
    - 若文本包含“自治县”:
      - 先按“自治县”分隔, 取前面的文本作为 base（如“岑巩苗族侗族自治县” -> “岑巩苗族侗族”）
      - 再从 base 取前 2 个中文作为简称
      - 关键词包含: 简称、base、全称
    - 否则若文本包含“区”: 按第一个“区”分隔, 取前面文本作为核心名
    - 否则若文本包含“县”: 按第一个“县”分隔, 取前面文本作为核心名
    - 否则若文本包含“市”: 按第一个“市”分隔, 取前面文本作为核心名
    - 否则: 仅使用原文本

    另外, 会将所属市、所属省名称一并加入关键词列表, 便于联想搜索.
    """
    if not district_raw:
        return "", []

    text = district_raw.strip()
    if not text:
        return "", []

    main = text
    keywords: List[str] = []
    core = ""
    base_before_suffix = ""

    if "自治县" in main:
        idx = main.find("自治县")
        head = main[:idx].strip()
        base_before_suffix = head or main
        base = base_before_suffix
        core = base[:2] if len(base) >= 2 else base
    elif "区" in main:
        idx = main.find("区")
        head = main[:idx].strip()
        core = head or main
    elif "县" in main:
        idx = main.find("县")
        head = main[:idx].strip()
        core = head or main
    elif "市" in main:
        idx = main.find("市")
        head = main[:idx].strip()
        core = head or main
    else:
        core = main

    if core and core not in keywords:
        keywords.append(core)
    if base_before_suffix and base_before_suffix not in keywords:
        keywords.append(base_before_suffix)
    if main and main not in keywords:
        keywords.append(main)

    if city_name and city_name not in keywords:
        keywords.append(city_name)
    if province_name and province_name not in keywords:
        keywords.append(province_name)
    if province_raw and province_raw != province_name and province_raw not in keywords:
        keywords.append(province_raw)

    return main, keywords


def build_street_keywords(
    street_raw: str,
    city_name: str,
    district_name: str,
    province_name: str,
    province_raw: str,
) -> Tuple[str, List[str]]:
    """拆分乡镇/街道（street）级名称和检索关键词列表.

    规则优先级（按出现顺序匹配第一个后缀）:
    - 若文本包含“街道”: 按“街道”分隔, 取前面文本作为核心名
    - 否则若文本包含“乡”: 按“乡”分隔, 取前面文本作为核心名
    - 否则若文本包含“县”: 按“县”分隔, 取前面文本作为核心名
    - 否则若文本包含“镇”: 按“镇”分隔, 取前面文本作为核心名
    - 否则若文本包含“团”: 按“团”分隔, 取前面文本作为核心名
    - 否则: 仅使用原文本

    为了搜索联想效果, 会将所属区/县、市、省名称一并加入关键词列表.
    """
    if not street_raw:
        return "", []

    text = street_raw.strip()
    if not text:
        return "", []

    main = text
    keywords: List[str] = []
    core = ""

    # 按优先级依次判断后缀
    if "街道" in main:
        idx = main.find("街道")
        head = main[:idx].strip()
        core = head or main
    elif "乡" in main:
        idx = main.find("乡")
        head = main[:idx].strip()
        core = head or main
    elif "县" in main:
        idx = main.find("县")
        head = main[:idx].strip()
        core = head or main
    elif "镇" in main:
        idx = main.find("镇")
        head = main[:idx].strip()
        core = head or main
    elif "团" in main:
        idx = main.find("团")
        head = main[:idx].strip()
        core = head or main
    else:
        core = main

    if core and core not in keywords:
        keywords.append(core)
    if main and main not in keywords:
        keywords.append(main)

    # 加入上级行政区名称
    if district_name and district_name not in keywords:
        keywords.append(district_name)
    if city_name and city_name not in keywords:
        keywords.append(city_name)
    if province_name and province_name not in keywords:
        keywords.append(province_name)
    if province_raw and province_raw != province_name and province_raw not in keywords:
        keywords.append(province_raw)

    return main, keywords

