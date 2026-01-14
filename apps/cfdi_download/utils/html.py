"""
HTML 处理工具模块

提供 HTML 内容检查和验证功能。
"""

import re


def has_html_tags(content: str) -> bool:
    """检查内容是否包含 HTML 标签

    Args:
        content: 响应内容字符串

    Returns:
        bool: 如果包含 HTML 标签返回 True，否则返回 False
    """
    if not content or not content.strip():
        return False

    # 使用正则表达式检查是否包含 HTML 标签
    # 匹配常见的 HTML 标签，如 <html>, <body>, <div>, <p>, <span>, <table> 等
    html_tag_pattern = re.compile(
        r"<[a-zA-Z][a-zA-Z0-9]*[^>]*>", re.IGNORECASE | re.MULTILINE
    )
    return bool(html_tag_pattern.search(content))
