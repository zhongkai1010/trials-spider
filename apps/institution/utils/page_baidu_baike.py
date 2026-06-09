"""百度百科页面解析工具函数。

用于从百度百科机构页面中提取匹配到的机构标准名称等信息。
"""

from __future__ import annotations

import logging
from typing import Optional

from playwright.sync_api import Page


def _normalize_baike_title(title: str) -> str:
    """标准化百度百科标题，去掉常见后缀，例如 "_百度百科"、" - 百度百科"。"""
    t = (title or "").strip()
    if not t:
        return ""

    # 典型标题格式：宜宾市第三人民医院_百度百科
    # 也可能是：宜宾市第三人民医院 - 百度百科
    for suffix in ("_百度百科", " - 百度百科"):
        if t.endswith(suffix):
            t = t[: -len(suffix)].strip()
            break
    return t


def get_matched_name_from_page(
    page: Page,
    logger: logging.Logger,
) -> Optional[str]:
    """从百度百科页面提取匹配到的机构名称。

    默认优先使用页面标题，例如：
    - URL: https://baike.baidu.com/item/%E5%AE%9C%E5%AE%BE%E5%B8%82%E7%AC%AC%E4%B8%89%E4%BA%BA%E6%B0%91%E5%8C%BB%E9%99%A2
    - page.title(): "宜宾市第三人民医院_百度百科"
    - 规范化后得到: "宜宾市第三人民医院"

    Args:
        page: 已经打开的百度百科机构页面。
        logger: 日志对象。

    Returns:
        提取到的机构标准名称（clean_name），未匹配则返回 None。
    """
    # 1) 优先使用页面标题
    try:
        raw_title = page.title() or ""
    except Exception as e:
        logger.debug(" 获取百度百科页面标题异常: {}", e)
        raw_title = ""

    norm_title = _normalize_baike_title(raw_title)
    if norm_title:
        logger.debug(" 百度百科解析到标题: raw={}, normalized={}", raw_title, norm_title)
        return norm_title

    # 2) 备用方案：尝试从 h1 中获取标题
    try:
        h1 = page.query_selector("h1")
        if h1 is not None:
            h1_text = (h1.inner_text() or "").strip()
            if h1_text:
                logger.debug(" 百度百科从 h1 提取到标题: {}", h1_text)
                return h1_text
    except Exception as e:
        logger.debug(" 从 h1 提取百度百科标题异常: {}", e)

    logger.debug(" 百度百科未能解析到有效标题")
    return None
