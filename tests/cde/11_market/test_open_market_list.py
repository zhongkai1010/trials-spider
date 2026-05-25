"""打开 CDE 上市后变更公示页面，逐条打开详情页抓取字段并与列表数据合并打印。

使用 common.browser_sync 公共模块，打开页面后填写分页页码 10，
点击确定并监听 getPostMarketList 响应，遍历 records 根据 acceptidCODE
打开详情页抓取详细信息，合并后逐行打印。
URL: https://www.cde.org.cn/main/xxgk/listpage/b40868b5e21c038a6aa8b4319d21b07d
"""

import sys
from pathlib import Path
from typing import Any, Dict, List

from playwright.sync_api import Locator, Page, sync_playwright

# 添加项目根目录到路径, 以便直接运行本文件时能找到 common 包 (未 pip install -e . 时)
_project_root = Path(__file__).resolve().parent.parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from common.browser import BrowserConfig, load_browser_config  # noqa: E402
from common.browser_sync import create_browser, create_browser_context, create_browser_page  # noqa: E402
from common.config import load_config  # noqa: E402

TARGET_URL = "https://www.cde.org.cn/main/xxgk/listpage/b40868b5e21c038a6aa8b4319d21b07d"
CONTENT_ID = "content_b40868b5e21c038a6aa8b4319d21b07d"
PAGE_TIMEOUT_MS = 60000


def fill_page_input(content: Locator, value: str = "10") -> None:
    """在上市后变更公示分页区填写页码输入框。

    Args:
        content: 列表页 content 容器定位器。
        value: 要填写的页码字符串。
    """
    input_el = content.locator(".layui-laypage-skip .layui-input")
    input_el.wait_for(state="attached", timeout=10000)
    input_el.fill(value)
    print(f"  已填写页码输入框: {value}")

 
def click_laypage_confirm(content: Locator, page: Page, timeout_ms: int = PAGE_TIMEOUT_MS) -> Dict[str, Any]:
    """点击分页确定按钮，监听 getPostMarketList 响应并返回 JSON。

    Args:
        content: 列表页 content 容器定位器。
        page: Playwright 页面对象。
        timeout_ms: 等待接口响应超时时间，单位毫秒。

    Returns:
        ``getPostMarketList`` 接口返回的 JSON 数据。
    """
    btn_el = content.locator(".layui-laypage-skip .layui-laypage-btn")
    btn_el.wait_for(state="attached", timeout=50000)
    with page.expect_response("**/main/xxgk/getPostMarketList*", timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
    print("  已点击分页确认按钮, 已收到 getPostMarketList 响应")
    response = response_info.value
    data = response.json()
    print(f"  分页接口 HTTP 状态: {response.status}")
    return data


def _cell_text_after(row: Locator, label: str) -> str:
    """在表格行中查找 label 文字后面的 <td> 内容。

    Args:
        row: 表格行定位器。
        label: 标签文字（如 ``"受理号:"``）。

    Returns:
        label 后面紧邻的 td 文本，未找到返回空字符串。
    """
    c = row.locator("td").count()
    for i in range(c):
        td = row.locator("td").nth(i)
        if td.inner_text().strip() == label and i + 1 < c:
            return row.locator("td").nth(i + 1).inner_text().strip()
    return ""


def scrape_postmarket_detail(page: Page, timeout_ms: int = PAGE_TIMEOUT_MS) -> Dict[str, str]:
    """打开上市药品详情页后抓取字段。

    Args:
        page: 已加载详情页的 Playwright Page 对象。
        timeout_ms: 等待超时毫秒数。

    Returns:
        包含受理号、药品名称、药品类型、注册分类、承办日期、公示日期、企业名称、附件的字典。
    """
    page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
    table = page.locator("table.detail_table")
    table.wait_for(state="attached", timeout=15000)

    # 通过 id 精确获取
    drug_name = ""
    try:
        drug_name = table.locator("#drgnamecn").inner_text().strip()
    except Exception:
        pass

    gsdate = ""
    try:
        gsdate = table.locator("#gsdate").inner_text().strip()
    except Exception:
        pass

    # 逐行遍历提取 label: value 对
    accept_id = ""
    drug_type = ""
    reg_class = ""
    accept_date = ""
    company_name = ""

    rows = table.locator("tr")
    row_count = rows.count()
    for ri in range(row_count):
        row = rows.nth(ri)
        tds = row.locator("td")
        td_count = tds.count()
        i = 0
        while i < td_count - 1:
            label = tds.nth(i).inner_text().strip()
            val = tds.nth(i + 1).inner_text().strip()
            if label == "受理号:":
                accept_id = val
            elif label == "药品类型:":
                drug_type = val
            elif label == "注册分类:":
                reg_class = val
            elif label == "承办日期:":
                accept_date = val
            elif label == "企业名称:":
                company_name = val
            i += 2

    # 附件列表
    attachments: List[str] = []
    attachment_links = table.locator("a.textLink")
    a_count = attachment_links.count()
    for ai in range(a_count):
        text = attachment_links.nth(ai).inner_text().strip()
        if text:
            attachments.append(text)

    return {
        "accept_id": accept_id,
        "drug_name": drug_name,
        "drug_type": drug_type,
        "reg_class": reg_class,
        "accept_date": accept_date,
        "gsdate": gsdate,
        "company_name": company_name,
        "attachments": "\n    ".join(attachments) if attachments else "无",
    }


def open_detail_and_merge(
    context,
    record: Dict[str, Any],
    idx: int,
    total: int,
    timeout_ms: int = PAGE_TIMEOUT_MS,
) -> Dict[str, Any]:
    """打开详情页新标签，抓取字段并与列表 record 合并。

    Args:
        context: Playwright BrowserContext。
        record: 列表接口返回的某条 record。
        idx: 当前序号（1 起始）。
        total: 总条数。
        timeout_ms: 等待超时毫秒数。

    Returns:
        合并后的完整字典。
    """
    accept_id_code = record.get("acceptidCODE", "")
    detail_url = f"https://www.cde.org.cn/main/xxgk/postmarketpage?acceptidCODE={accept_id_code}"
    print(f"\n  [{idx}/{total}] 正在打开详情: {detail_url}")

    detail_page = context.new_page()
    try:
        detail_page.goto(detail_url, timeout=timeout_ms)
        detail = scrape_postmarket_detail(detail_page, timeout_ms)
    finally:
        detail_page.close()

    return {**record, **detail}


def print_merged_record(record: Dict[str, Any], idx: int) -> None:
    """逐字段打印合并后的 record。

    Args:
        record: 合并后的完整数据字典。
        idx: 序号。
    """
    fields = [
        ("受理号", "accept_id"),
        ("药品名称", "drug_name"),
        ("药品类型", "drug_type"),
        ("注册分类", "reg_class"),
        ("承办日期", "accept_date"),
        ("公示日期", "gsdate"),
        ("企业名称", "company_name"),
    ]
    missing = []
    for cn_name, key in fields:
        val = record.get(key, "")
        if not val and key in ("accept_id", "drug_name"):
            val = f'<{key} 缺失>'
        print(f"  {cn_name}: {val}")
    att = record.get("attachments", "无")
    print(f"  相关附件: {att}")


def main() -> None:
    """打开上市后变更公示页面，填写分页页码并打印接口响应概要。"""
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

        print("  正在加载页面并监听 getPostMarketList 首次响应...")
        with page.expect_response(
            "**/main/xxgk/getPostMarketList*",
            timeout=PAGE_TIMEOUT_MS,
        ) as first_response_info:
            page.goto(TARGET_URL, timeout=browser_config.page_timeout)
        first_response = first_response_info.value
        print(f"  首次接口 HTTP 状态: {first_response.status}")
        page.wait_for_load_state("domcontentloaded", timeout=PAGE_TIMEOUT_MS)
        page.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
        print("  页面加载完成")

        print("-" * 60)
        print(f"  页面标题: {page.title()}")
        print(f"  当前 URL: {page.url}")
        print(f"  content 容器 ID: {CONTENT_ID}")

        print("-" * 60)
        content = page.locator(f"#{CONTENT_ID}")
        content.wait_for(state="attached", timeout=10000)
        print(f"  已定位 content: #{CONTENT_ID}")

        print("-" * 60)
        fill_page_input(content, "10")

        print("-" * 60)
        laypage_data = click_laypage_confirm(content, page)
        inner = laypage_data.get("data") or {}
        records = inner.get("records") or []
        pages = int(inner.get("pages", 0) or 0)
        total = int(inner.get("total", 0) or 0)
        print(f"  响应 records 条数: {len(records)}, 总页数 pages: {pages}, 总条数 total: {total}")

        print("-" * 60)
        print("  开始逐条打开详情页并合并字段...")
        merged_records: List[Dict[str, Any]] = []
        for i, record in enumerate(records, 1):
            try:
                merged = open_detail_and_merge(context, record, i, len(records))
                merged_records.append(merged)
                print_merged_record(merged, i)
            except Exception as exc:
                print(f"  [{i}/{len(records)}] 详情页抓取失败: {exc}")
                merged_records.append(record)

        print("-" * 60)
        print(f"  共处理 {len(merged_records)} 条记录")

        print("-" * 60)
        print("  按 Enter 关闭浏览器...")
        input()
        context.close()
        browser.close()
        print("  浏览器已关闭")


if __name__ == "__main__":
    print("=" * 60)
    print("  CDE 上市后变更公示页面测试")
    print("=" * 60)
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n  用户中断\n")
        sys.exit(1)
