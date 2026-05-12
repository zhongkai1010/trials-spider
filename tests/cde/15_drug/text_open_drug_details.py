"""打开 CDE 中国上市药品目录「品种详情」页，提取 ``table.drug-lists`` 字段后按回车关闭浏览器。

使用 common.browser_sync 公共模块，字段与 ``tests/nmpa/drug/details.html`` 中
``table.drug-lists`` 内各 ``td[id]`` 一致（约 2414–2503 行）。
说明书格内 ``<a class="download" onclick="defaultObj.methods.downloadFile('id','x.pdf')">``
对应前端 ``detail.js`` + ``common.js``：XHR GET ``{hymlj}/download/sms/{id}``；
本脚本仅根据 ``onclick`` 与当前页 ``hymlj`` 根路径拼出与前端一致的下载 URL，不发起点击、不拦截请求。
URL: https://www.cde.org.cn/hymlj/detailPage/e2a35d2a49b67797ad991d9f167d3109
"""

import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from playwright.sync_api import Page, sync_playwright

_project_root = Path(__file__).resolve().parent.parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from common.browser import BrowserConfig, load_browser_config  # noqa: E402
from common.browser_sync import create_browser, create_browser_context, create_browser_page  # noqa: E402
from common.config import load_config  # noqa: E402

TARGET_URL = "https://www.cde.org.cn/hymlj/detailPage/e2a35d2a49b67797ad991d9f167d3109"
PAGE_TIMEOUT_MS = 60000

# (元素 id, 展示用标签) — 与 details.html 中 drug-lists 表格列顺序一致
DRUG_DETAIL_CELL_IDS: List[Tuple[str, str]] = [
    ("hxcf", "活性成分"),
    ("hxcfen", "活性成分（英文）"),
    ("ypmc", "药品名称"),
    ("ypmcen", "药品名称（英文）"),
    ("spm", "商品名"),
    ("spmen", "商品名（英文）"),
    ("jx", "剂型"),
    ("gytj", "给药途径"),
    ("gg", "规格"),
    ("cbzj", "参比制剂"),
    ("jpxzl", "ATC代码"),
    ("pzwh", "批准文号/注册证号"),
    ("scpzrq", "批准日期"),
    ("ssxkzcyr", "上市许可持有人"),
    ("sccs", "生产厂商"),
    ("ssxszt", "上市销售状况"),
    ("sllb", "收录类别"),
    ("smsContent", "说明书"),
    ("spbgContent", "审评报告"),
]


def extract_drug_detail_table(page: Page) -> Dict[str, str]:
    """在整页下等待 ``table.drug-lists``，按 ``td[id]`` 读取单元格 ``inner_text``。"""
    table = page.locator("table.drug-lists").first
    table.wait_for(state="attached", timeout=PAGE_TIMEOUT_MS)
    out: Dict[str, str] = {}
    for elem_id, label in DRUG_DETAIL_CELL_IDS:
        cell = page.locator(f"#{elem_id}").first
        cell.wait_for(state="attached", timeout=15000)
        text = cell.inner_text()
        out[label] = text.strip()
    return out


def print_drug_detail_rows(fields: Dict[str, str]) -> None:
    """将提取结果打印到控制台。"""
    for label, value in fields.items():
        display = value if value else "(空)"
        print(f"  {label}: {display}")


def parse_sms_download_onclick(onclick: str) -> Tuple[Optional[str], Optional[str]]:
    """解析 ``onclick`` 中 ``downloadFile('附件id', '文件名.pdf')``（与 ``details.html`` 一致）。"""
    m = re.search(
        r"downloadFile\s*\(\s*['\"]([^'\"]+)['\"]\s*,\s*['\"]([^'\"]*)['\"]\s*\)",
        onclick or "",
        flags=re.IGNORECASE,
    )
    if not m:
        return None, None
    return m.group(1), m.group(2)


def hymlj_root_url(page: Page) -> str:
    """当前详情页所在 ``…/hymlj`` 根路径，用于与 ``getRootPath()`` 对齐拼链。"""
    m = re.match(r"(https?://[^/]+/hymlj)", page.url)
    if m:
        return m.group(1).rstrip("/")
    return "https://www.cde.org.cn/hymlj"


def print_sms_download_inferred_url(page: Page) -> None:
    """读取 ``#smsContent`` 内下载链的 ``onclick``，打印与前端一致的 ``…/download/sms/{id}``（不点击、不抓包）。"""
    sms_cell = page.locator("#smsContent").first
    sms_cell.wait_for(state="attached", timeout=15000)

    dl = page.locator("#smsContent a.download")
    if dl.count() == 0:
        link = page.locator("#smsContent a").filter(has_text="下载附件").first
    else:
        link = dl.first
    try:
        link.wait_for(state="attached", timeout=8000)
    except Exception:  # noqa: BLE001
        print("  说明书无下载链接节点（可能为暂无），无法拼链")
        return

    onclick = link.get_attribute("onclick") or ""
    file_id, _file_name = parse_sms_download_onclick(onclick)
    if not file_id:
        print("  未从 onclick 解析到附件 id，无法拼链")
        return
    inferred = f"{hymlj_root_url(page)}/download/sms/{file_id}"
    print(f"  与前端一致的拼链（XHR 目标）: {inferred}")


def main() -> None:
    """打开详情页，提取 drug-lists 表格，按回车关闭。"""
    config_path = Path(__file__).resolve().parent.parent.parent.parent / "apps" / "nmpa" / "config.ini"
    if config_path.exists():
        config = load_config(config_path)
        browser_config = load_browser_config(config)
        browser_config.headless = False
        browser_config.page_timeout = PAGE_TIMEOUT_MS
        print(f"  已从 {config_path} 加载浏览器配置")
    else:
        browser_config = BrowserConfig(
            headless=False,
            slow_mo=100,
            page_timeout=PAGE_TIMEOUT_MS,
            viewport_width=1920,
            viewport_height=1080,
            locale="zh-CN",
            timezone="Asia/Shanghai",
        )
        print("  使用默认浏览器配置")

    print(f"  目标 URL: {TARGET_URL}")
    print("  无头模式: %s" % browser_config.headless)
    print("-" * 60)

    with sync_playwright() as playwright:
        browser = create_browser(playwright, browser_config)
        print("  浏览器实例已创建")
        context = create_browser_context(browser, browser_config)
        print("  浏览器上下文已创建")
        page = create_browser_page(context)
        print("  页面已初始化")

        page.goto(TARGET_URL, timeout=browser_config.page_timeout)
        print("  正在加载页面...")
        page.wait_for_load_state("domcontentloaded", timeout=PAGE_TIMEOUT_MS)
        page.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
        print("  页面加载完成")

        title = page.title()
        url = page.url
        print("-" * 60)
        print(f"  页面标题: {title}")
        print(f"  当前 URL: {url}")

        print("-" * 60)
        print("  提取 table.drug-lists（各 td[id]）")
        fields = extract_drug_detail_table(page)
        print_drug_detail_rows(fields)

        print("-" * 60)
        print("  说明书：拼出与前端一致的下载 URL（XHR 目标）")
        print_sms_download_inferred_url(page)

        print("-" * 60)
        print("  按 Enter 关闭浏览器...")
        input()
        context.close()
        browser.close()
        print("  浏览器已关闭")


if __name__ == "__main__":
    print("=" * 60)
    print("  NMPA 中国上市药品目录 — 品种详情（浏览器）")
    print("=" * 60)
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n  用户中断\n")
        sys.exit(1)
