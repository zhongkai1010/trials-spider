"""打开 CDE 上市药品详情页面，提取药品信息与附件信息。

使用 common.browser_sync 公共模块打开详情页，解析 ``table.detail_table`` 中的
「药品信息」与「相关附件信息」内容。
URL: https://www.cde.org.cn/main/xxgk/postmarketpage?acceptidCODE=48e6f6097a87409977474b31127572ed
"""

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

from playwright.sync_api import Page, sync_playwright

# 添加项目根目录到路径, 以便直接运行本文件时能找到 common 包 (未 pip install -e . 时)
_project_root = Path(__file__).resolve().parent.parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from common.browser import BrowserConfig, load_browser_config  # noqa: E402
from common.browser_sync import create_browser, create_browser_context, create_browser_page  # noqa: E402
from common.config import load_config  # noqa: E402

TARGET_URL = "https://www.cde.org.cn/main/xxgk/postmarketpage?acceptidCODE=48e6f6097a87409977474b31127572ed"
PAGE_TIMEOUT_MS = 60000


def clean_label(text: str) -> str:
    """清洗详情表格左侧标签文本。

    Args:
        text: 原始标签文本。

    Returns:
        去掉中英文冒号与首尾空白后的标签。
    """
    result = text.strip().rstrip(":：")
    return result


def extract_detail_table(page: Page) -> Dict[str, Any]:
    """提取详情页表格中的药品信息和附件信息。

    Args:
        page: 已打开详情 URL 的 Playwright 页面对象。

    Returns:
        包含 ``drug_info`` 与 ``attachments`` 的字典。
    """
    table = page.locator("table.detail_table").first
    table.wait_for(state="attached", timeout=PAGE_TIMEOUT_MS)

    drug_info: Dict[str, str] = {}
    attachments: List[Dict[str, str]] = []
    section = ""
    rows = table.locator("tbody tr")
    for row_index in range(rows.count()):
        row = rows.nth(row_index)
        cells = [text.strip() for text in row.locator("td").all_inner_texts()]
        row_class = row.get_attribute("class") or ""
        if "detail_title" in row_class and cells:
            section = cells[0]
            continue
        if section == "药品信息":
            for cell_index in range(0, len(cells) - 1, 2):
                label = clean_label(cells[cell_index])
                value = cells[cell_index + 1].strip()
                if label:
                    drug_info[label] = value
            continue
        if section == "相关附件信息":
            links = row.locator("a.textLink")
            for link_index in range(links.count()):
                link = links.nth(link_index)
                attachments.append(
                    {
                        "text": (link.inner_text() or "").strip(),
                        "file_id": link.get_attribute("data-fileid") or "",
                        "accept_id": link.get_attribute("data-acceptid") or "",
                        "filename": link.get_attribute("data-filename") or "",
                    }
                )

    result = {
        "drug_info": drug_info,
        "attachments": attachments,
    }
    return result


def main() -> None:
    """打开详情页并打印提取结果。"""
    config_path = _project_root / "apps" / "cde" / "config.ini"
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

        print("-" * 60)
        print(f"  页面标题: {page.title()}")
        print(f"  当前 URL: {page.url}")

        print("-" * 60)
        detail = extract_detail_table(page)
        print(json.dumps(detail, ensure_ascii=False, indent=2))

        print("-" * 60)
        print("  按 Enter 关闭浏览器...")
        input()
        context.close()
        browser.close()
        print("  浏览器已关闭")


if __name__ == "__main__":
    print("=" * 60)
    print("  CDE 上市药品详情页面测试")
    print("=" * 60)
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n  用户中断\n")
        sys.exit(1)
