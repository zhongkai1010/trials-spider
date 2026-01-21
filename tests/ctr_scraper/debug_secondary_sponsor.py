"""
调试脚本：检查试验主办单位的选择器
"""

import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from selectolax.parser import HTMLParser

# 读取 HTML 文件
html_file = Path(__file__).parent / "ChiCTR2400095053.html"
with open(html_file, "r", encoding="utf-8") as f:
    html_content = f.read()

tree = HTMLParser(html_content)

# 测试当前的选择器
print("=" * 80)
print("测试当前选择器:")
print("=" * 80)
selector = "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(5) > td:nth-of-type(2) > table > tbody"
elements = tree.css(selector)
print(f"选择器: {selector}")
print(f"找到元素数量: {len(elements)}")
if elements:
    print(f"第一个元素的 HTML (前500字符):\n{(elements[0].html or '')[:500]}")
else:
    print("未找到元素！")

print("\n" + "=" * 80)
print("逐步检查选择器路径:")
print("=" * 80)

# 逐步检查
steps = [
    ("html > body", "body"),
    ("html > body > div:nth-of-type(1)", "第一个 div"),
    ("html > body > div:nth-of-type(1) > div", "第二个 div"),
    ("html > body > div:nth-of-type(1) > div > div:nth-of-type(3)", "第三个 div"),
    (
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6)",
        "第六个 div",
    ),
    (
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1)",
        "第一个 table",
    ),
    (
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody",
        "tbody",
    ),
    (
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(5)",
        "第五个 tr",
    ),
    (
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(5) > td:nth-of-type(2)",
        "第二个 td",
    ),
    (
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(5) > td:nth-of-type(2) > table",
        "嵌套的 table",
    ),
    (
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(5) > td:nth-of-type(2) > table > tbody",
        "嵌套的 tbody",
    ),
]

for selector, description in steps:
    elements = tree.css(selector)
    print(f"\n{description}:")
    print(f"  选择器: {selector}")
    print(f"  找到元素数量: {len(elements)}")
    if elements:
        if len(elements) == 1:
            text = elements[0].text(strip=True) or ""
            if len(text) > 100:
                text = text[:100] + "..."
            print(f"  文本内容: {text}")
        else:
            print(f"  第一个元素文本: {(elements[0].text(strip=True) or '')[:100]}")
    else:
        print("  ❌ 未找到元素！")

print("\n" + "=" * 80)
print("尝试其他选择器:")
print("=" * 80)

# 尝试使用 class 选择器
alt_selectors = [
    (
        "使用 project-ms class",
        ".project-ms:nth-of-type(6) > table > tbody > tr:nth-of-type(5) > td:nth-of-type(2) > table > tbody",
    ),
    ("查找包含'试验主办单位'的 tr", "tr:contains('试验主办单位')"),
    ("查找包含'Secondary sponsor'的 tr", "tr:contains('Secondary sponsor')"),
]

for desc, selector in alt_selectors:
    try:
        elements = tree.css(selector)
        print(f"\n{desc}:")
        print(f"  选择器: {selector}")
        print(f"  找到元素数量: {len(elements)}")
        if elements:
            print(f"  第一个元素 HTML (前200字符): {(elements[0].html or '')[:200]}")
    except Exception as e:
        print(f"\n{desc}:")
        print(f"  选择器: {selector}")
        print(f"  错误: {e}")

print("\n" + "=" * 80)
print("查找所有包含'试验主办单位'的元素:")
print("=" * 80)

# 查找包含特定文本的元素
all_tables = tree.css("table")
for idx, table in enumerate(all_tables, 1):
    text = table.text() or ""
    if "试验主办单位" in text or "Secondary sponsor" in text:
        print(f"\n表格 {idx}:")
        print(f"  包含'试验主办单位'或'Secondary sponsor'")
        # 查找这个表格的路径
        parent = table.parent
        path = []
        while parent:
            if hasattr(parent, "tag"):
                path.insert(0, parent.tag)
            parent = getattr(parent, "parent", None)
        print(f"  路径: {' > '.join(path[:10])}")  # 只显示前10层
        print(f"  HTML (前300字符): {(table.html or '')[:300]}")
