"""
测试脚本：检查试验主办单位内部字段的解析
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

# 使用当前代码中的选择器找到 tbody
selector = "html > body > div > div > div.retrieve-box > div:nth-child(6) > table:nth-child(1) > tbody > tr:nth-child(5) > td:nth-child(2) > table > tbody"
secondary_sponsor_elements = tree.css(selector)

print("=" * 80)
print("测试选择器:")
print("=" * 80)
print(f"选择器: {selector}")
print(f"找到元素数量: {len(secondary_sponsor_elements)}")

if not secondary_sponsor_elements:
    print("❌ 未找到 tbody 元素！")
    exit(1)

table = secondary_sponsor_elements[0]
print(f"\n找到的 tbody HTML (前1000字符):")
print(table.html[:1000])

# 创建新的 HTMLParser 来解析这个 table
table_tree = HTMLParser(str(table.html))

print("\n" + "=" * 80)
print("测试各个字段的选择器:")
print("=" * 80)

# 测试每个字段
fields = [
    ("country", "tr:nth-of-type(1) > td:nth-of-type(2) > p"),
    ("country_en", "tr:nth-of-type(2) > td:nth-of-type(2) > p"),
    ("province", "tr:nth-of-type(1) > td:nth-of-type(4) > p"),
    ("province_en", "tr:nth-of-type(2) > td:nth-of-type(4) > p"),
    ("city", "tr:nth-of-type(1) > td:nth-of-type(6) > p"),
    ("city_en", "tr:nth-of-type(2) > td:nth-of-type(6) > p"),
    ("institution_hospital", "tr:nth-of-type(3) > td:nth-of-type(2) > p"),
    ("institution_hospital_en", "tr:nth-of-type(4) > td:nth-of-type(2) > p"),
    ("address", "tr:nth-of-type(3) > td:nth-of-type(4) > p"),
    ("address_en", "tr:nth-of-type(4) > td:nth-of-type(4) > p"),
]

for field_name, field_selector in fields:
    element = table_tree.css_first(field_selector)
    if element:
        text = element.text(strip=True)
        print(f"[OK] {field_name}: '{text}'")
        print(f"   选择器: {field_selector}")
    else:
        print(f"[FAIL] {field_name}: 未找到")
        print(f"   选择器: {field_selector}")
        
        # 尝试查找所有 tr
        all_trs = table_tree.css("tr")
        print(f"   找到的 tr 数量: {len(all_trs)}")
        if len(all_trs) > 0:
            print(f"   第一个 tr 的 HTML (前200字符): {all_trs[0].html[:200]}")

print("\n" + "=" * 80)
print("检查所有 tr 的结构:")
print("=" * 80)

all_trs = table_tree.css("tr")
for idx, tr in enumerate(all_trs, 1):
    print(f"\n第 {idx} 个 tr:")
    tds = tr.css("td")
    print(f"  td 数量: {len(tds)}")
    for td_idx, td in enumerate(tds, 1):
        text = td.text(strip=True)
        if len(text) > 50:
            text = text[:50] + "..."
        print(f"    td[{td_idx}]: {text}")
