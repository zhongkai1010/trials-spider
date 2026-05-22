"""诊断脚本：确认 safety_committee td 内部结构"""

from pathlib import Path

from selectolax.parser import HTMLParser

for name in ["2022_07_31_ChiCTR2200062039.html", "2022_07_24_ChiCTR2200055235.html"]:
    fpath = Path(__file__).parent / name
    if not fpath.exists():
        continue
    html = fpath.read_text(encoding="utf-8")
    tree = HTMLParser(html)
    print(f"=== {name} ===")
    sel = "div.retrieve-box > div:nth-of-type(14) > table > tbody > tr:nth-of-type(6) > td:nth-of-type(2)"
    node = tree.css_first(sel)
    if node:
        print(f"  text: {node.text(strip=True)!r}")
        print(f"  html: {node.html[:300]!r}")
        # Check for p elements
        ps = node.css("p")
        print(f"  p elements: {len(ps)}")
        for pi, p in enumerate(ps):
            cls = p.attributes.get("class", "")
            print(f"    p[{pi}] class={cls!r} text={p.text(strip=True)!r}")
    print()
