"""诊断脚本：确认 safety_committee 位置"""

from pathlib import Path

from selectolax.parser import HTMLParser

# 检查两个 HTML 文件
for name in ["2022_07_31_ChiCTR2200062039.html", "2022_07_24_ChiCTR2200055235.html"]:
    fpath = Path(__file__).parent / name
    if not fpath.exists():
        print(f"文件不存在: {name}")
        continue
    html = fpath.read_text(encoding="utf-8")
    tree = HTMLParser(html)
    print(f"=== {name} ===")
    base14 = "div.retrieve-box > div:nth-of-type(14) > table > tbody"
    rows = tree.css(f"{base14} > tr")
    print(f"  Section 14 rows: {len(rows)}")
    for i, row in enumerate(rows):
        cells = row.css("td")
        sep = " | "
        parts = []
        for ci, cell in enumerate(cells):
            t = cell.text(strip=True)[:60]
            parts.append(f"td[{ci}]={t!r}")
        print(f"    tr[{i}] (nth-of-type({i + 1})) cells={len(cells)}: {sep.join(parts)}")
    print()
