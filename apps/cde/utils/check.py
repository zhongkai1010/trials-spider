"""CDE HTML 内容完整性校验

提供校验函数，检查 HTML 文本内容是否包含完整的信息部分。
"""

from typing import Dict


# 需要检查的信息部分标题
REQUIRED_SECTIONS = [
    ("一、题目和背景信息", "题目和背景信息"),
    ("二、申请人信息", "申请人信息"),
    ("三、临床试验信息", "临床试验信息"),
    ("四、研究者信息", "研究者信息"),
    ("五、伦理委员会信息", "伦理委员会信息"),
    ("六、试验状态信息", "试验状态信息"),
    ("七、临床试验结果摘要", "临床试验结果摘要"),
]


def check_html_completeness(html_content: str) -> Dict[str, bool]:
    """检查 HTML 内容是否包含完整的信息部分。

    检查 HTML 文本中是否包含以下必需部分：
    - 一、题目和背景信息
    - 二、申请人信息
    - 三、临床试验信息
    - 四、研究者信息
    - 五、伦理委员会信息
    - 六、试验状态信息
    - 七、临床试验结果摘要

    Args:
        html_content: HTML 文本内容

    Returns:
        字典，键为部分名称，值为是否存在（True/False）
        例如：
        {
            "题目和背景信息": True,
            "申请人信息": True,
            "临床试验信息": False,
            ...
        }
    """
    result: Dict[str, bool] = {}
    
    for full_title, short_name in REQUIRED_SECTIONS:
        # 检查是否包含完整的标题文本
        # 这些标题通常出现在 HTML 标签中，如：
        # <div class="searchDetailPartTit">一、题目和背景信息</div>
        # 或者 <div class="searchDetailPartTit" style="margin-top: 0;">一、题目和背景信息</div>
        # 优先检查完整标题（包含序号），如果没有则检查简短名称
        exists = full_title in html_content
        if not exists:
            # 如果完整标题不存在，检查简短名称
            exists = short_name in html_content
        
        result[short_name] = exists
    
    return result


def is_html_complete(html_content: str) -> bool:
    """检查 HTML 内容是否包含所有必需的信息部分。

    Args:
        html_content: HTML 文本内容

    Returns:
        如果所有必需部分都存在返回 True，否则返回 False
    """
    completeness = check_html_completeness(html_content)
    return all(completeness.values())


def get_missing_sections(html_content: str) -> list[str]:
    """获取缺失的信息部分列表。

    Args:
        html_content: HTML 文本内容

    Returns:
        缺失的部分名称列表
    """
    completeness = check_html_completeness(html_content)
    return [name for name, exists in completeness.items() if not exists]
