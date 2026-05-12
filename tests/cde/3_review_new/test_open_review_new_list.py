"""打开 CDE 新报任务列表页面，监听首次 getNewTaskList 接口响应。

使用 common.browser_sync 公共模块，打开目标链接时监听
``/main/xxgk/getNewTaskList`` 请求；只要收到响应并能解析结果，即认为链接打开成功。
URL: 先留空，手动填写到 TARGET_URL。
"""

import sys
from pathlib import Path

from playwright.sync_api import Locator, Page, TimeoutError as PlaywrightTimeoutError, sync_playwright

# 添加项目根目录到路径, 以便直接运行本文件时能找到 common 包 (未 pip install -e . 时)
_project_root = Path(__file__).resolve().parent.parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from common.browser import BrowserConfig  # noqa: E402
from common.browser_sync import create_browser, create_browser_context, create_browser_page  # noqa: E402

TARGET_URL = "https://www.cde.org.cn/main/xxgk/listpage/369ac7cfeb67c6000c33f85e6f374044"
CONTENT_ID = "content_369ac7cfeb67c6000c33f85e6f374044"
NEW_TASK_LIST_API = "https://www.cde.org.cn/main/xxgk/getNewTaskList*"
PAGE_TIMEOUT_MS = 60000
REVIEW_TASK_TYPE_SELECTORS = {
    "化药审评序列公示": ("#applytypecdeNewReportDiv", "applytypecdeNewReport"),
    "中药审评序列公示": ("#applytypecdeNewReportDivZy", "applytypecdeNewReportZy"),
    "生物制品审评序列公示": ("#applytypecdeNewReportDivSw", "applytypecdeNewReportSw"),
}
PUBLIC_TYPE_TEXT_HUAYAO = "化药审评序列公示"
PUBLIC_TYPE_TEXT_SHENGWU = "生物制品审评序列公示"
REVIEW_TASK_VALUE_ANDA = "ANDA"
ANDATAG_WRAP_SELECTOR = ".andatagDivNewReport"
ANDATAG_SELECT_ID = "andatagNewReport"
DRUGTYPE_WRAP_SELECTOR = ".drugtypeDivNewReport"
DRUGTYPE_SELECT_ID = "drugtypeNewReport"


def create_test_browser_config() -> BrowserConfig:
    """创建 CDE 测试浏览器配置。

    Returns:
        写死在脚本中的浏览器配置。
    """
    browser_config = BrowserConfig(
        headless=False,
        slow_mo=100,
        page_timeout=PAGE_TIMEOUT_MS,
        viewport_width=1920,
        viewport_height=1080,
        locale="zh-CN",
        timezone="Asia/Shanghai",
    )
    return browser_config


def open_url_and_wait_new_task_list(page: Page, target_url: str) -> None:
    """打开目标链接并等待 getNewTaskList 首次响应。

    Args:
        page: Playwright 页面对象。
        target_url: 要打开的 CDE 页面链接；为空时脚本会提示先填写。

    Returns:
        None。收到并解析 ``getNewTaskList`` 响应后直接打印成功信息。
    """
    url = target_url.strip()
    if not url:
        raise ValueError("请先填写 TARGET_URL 后再运行脚本")

    print("  正在加载页面并监听 getNewTaskList 首次响应...")
    with page.expect_response(
        NEW_TASK_LIST_API,
        timeout=PAGE_TIMEOUT_MS,
    ) as first_response_info:
        page.goto(url, timeout=PAGE_TIMEOUT_MS)

    response = first_response_info.value
    response.json()
    print(f"  首次接口 HTTP 状态: {response.status}")
    print("  已收到 getNewTaskList 响应, 链接打开成功")


def get_public_type_options(content: Locator) -> list[dict[str, str]]:
    """获取新报任务公示的公示类型下拉选项。

    Args:
        content: 新报任务页面 content 容器定位器。

    Returns:
        ``#splxtype`` 下拉框中的选项列表，每项包含 value 与 text。
    """
    public_type_select = content.locator("select#splxtype")
    public_type_select.wait_for(state="attached", timeout=10000)
    options = public_type_select.locator("option").evaluate_all(
        "nodes => nodes.map(n => ({ value: n.value, text: n.textContent?.trim() || '' }))"
    )
    return options


def open_layui_select(select_form: Locator) -> None:
    """展开 layui 渲染后的下拉框。

    Args:
        select_form: 原生 select 后面的 ``.layui-form-select`` 定位器。
    """
    select_form.wait_for(state="visible", timeout=10000)
    select_form.click(force=True)

    dropdown = select_form.locator("dl.layui-anim")
    try:
        dropdown.wait_for(state="visible", timeout=1000)
    except PlaywrightTimeoutError:
        select_form.evaluate("node => node.classList.add('layui-form-selected')")
        dropdown.wait_for(state="visible", timeout=5000)


def set_public_type_option(content: Locator, option: dict[str, str]) -> None:
    """设置新报任务公示的公示类型下拉选项。

    Args:
        content: 新报任务页面 content 容器定位器。
        option: ``#splxtype`` 的选项信息，需包含 value 与 text。
    """
    public_type_form = content.locator("select#splxtype ~ .layui-form-select")
    open_layui_select(public_type_form)

    option_el = public_type_form.locator("dl.layui-anim dd").get_by_text(option["text"], exact=True)
    option_el.wait_for(state="visible", timeout=5000)
    option_el.click(force=True)
    print(f"  已设置公示类型: value={option['value']!r}, text={option['text']!r}")


def get_review_task_type_container(content: Locator, public_type_option: dict[str, str]) -> tuple[Locator, str]:
    """根据公示类型获取当前可见的审评任务分类容器。

    Args:
        content: 新报任务页面 content 容器定位器。
        public_type_option: ``#splxtype`` 的选项信息，需包含 value 与 text。

    Returns:
        当前公示类型对应的审评任务分类容器，以及容器内 select 的 id。
    """
    public_type_text = public_type_option["text"]
    selector_info = REVIEW_TASK_TYPE_SELECTORS.get(public_type_text)
    if selector_info is None:
        raise ValueError(f"未配置公示类型对应的审评任务分类: {public_type_text}")

    container_selector, select_id = selector_info
    container = content.locator(container_selector)
    container.wait_for(state="visible", timeout=10000)
    return container, select_id


def get_review_task_type_options(content: Locator, public_type_option: dict[str, str]) -> list[dict[str, str]]:
    """获取新报任务公示的审评任务分类下拉选项。

    Args:
        content: 新报任务页面 content 容器定位器。
        public_type_option: ``#splxtype`` 的选项信息，需包含 value 与 text。

    Returns:
        当前公示类型对应的审评任务分类下拉框选项列表，每项包含 value 与 text。
    """
    container, select_id = get_review_task_type_container(content, public_type_option)
    task_type_select = container.locator(f"select#{select_id}")
    task_type_select.wait_for(state="attached", timeout=10000)
    options = task_type_select.locator("option").evaluate_all(
        "nodes => nodes.map(n => ({ value: n.value, text: n.textContent?.trim() || '' }))"
    )
    return options


def set_review_task_type_option(
    content: Locator,
    public_type_option: dict[str, str],
    option: dict[str, str],
) -> None:
    """设置新报任务公示的审评任务分类下拉选项。

    切换 layui 选项时站点未必会再次请求 ``getNewTaskList``，因此此处只负责 UI 选择；
    实际列表刷新由后续的 ``click_new_report_search_button`` 监听接口完成。

    Args:
        content: 新报任务页面 content 容器定位器。
        public_type_option: ``#splxtype`` 的选项信息，需包含 value 与 text。
        option: 当前审评任务分类 select 的选项信息，需包含 value 与 text。
    """
    container, select_id = get_review_task_type_container(content, public_type_option)
    task_type_form = container.locator(f"select#{select_id} ~ .layui-form-select")
    open_layui_select(task_type_form)

    option_el = task_type_form.locator("dl.layui-anim dd").get_by_text(option["text"], exact=True)
    option_el.wait_for(state="visible", timeout=5000)
    option_el.click(force=True)
    print(f"  已设置审评任务分类: value={option['value']!r}, text={option['text']!r}")


def get_drugtype_new_report_options(content: Locator) -> list[dict[str, str]]:
    """获取生物制品场景下 ``#drugtypeNewReport`` 下拉选项。

    Args:
        content: 新报任务页面 content 容器定位器。

    Returns:
        药品类型下拉框中的选项列表，每项包含 value 与 text。
    """
    drug_wrap = content.locator(DRUGTYPE_WRAP_SELECTOR)
    drug_wrap.wait_for(state="visible", timeout=10000)
    drug_select = drug_wrap.locator(f"select#{DRUGTYPE_SELECT_ID}")
    drug_select.wait_for(state="attached", timeout=10000)
    options = drug_select.locator("option").evaluate_all(
        "nodes => nodes.map(n => ({ value: n.value, text: n.textContent?.trim() || '' }))"
    )
    return options


def set_drugtype_new_report_option(content: Locator, drug_option: dict[str, str]) -> None:
    """设置 ``#drugtypeNewReport`` layui 下拉选项。

    Args:
        content: 新报任务页面 content 容器定位器。
        drug_option: ``#drugtypeNewReport`` 的选项信息，需包含 value 与 text。
    """
    drug_wrap = content.locator(DRUGTYPE_WRAP_SELECTOR)
    drug_wrap.wait_for(state="visible", timeout=10000)
    drug_form = drug_wrap.locator(f"select#{DRUGTYPE_SELECT_ID} ~ .layui-form-select")
    open_layui_select(drug_form)

    option_el = drug_form.locator("dl.layui-anim dd").get_by_text(drug_option["text"], exact=True)
    option_el.wait_for(state="visible", timeout=5000)
    option_el.click(force=True)
    print(f"  已设置药品类型: value={drug_option['value']!r}, text={drug_option['text']!r}")


def get_andatag_new_report_options(content: Locator) -> list[dict[str, str]]:
    """获取化药 ANDA 场景下 ``#andatagNewReport`` 下拉选项。

    Args:
        content: 新报任务页面 content 容器定位器。

    Returns:
        ANDA 细分标签下拉框中的选项列表，每项包含 value 与 text。
    """
    andatag_wrap = content.locator(ANDATAG_WRAP_SELECTOR)
    andatag_wrap.wait_for(state="visible", timeout=10000)
    andatag_select = andatag_wrap.locator(f"select#{ANDATAG_SELECT_ID}")
    andatag_select.wait_for(state="attached", timeout=10000)
    options = andatag_select.locator("option").evaluate_all(
        "nodes => nodes.map(n => ({ value: n.value, text: n.textContent?.trim() || '' }))"
    )
    return options


def set_andatag_new_report_option(content: Locator, andatag_option: dict[str, str]) -> None:
    """设置 ``#andatagNewReport`` layui 下拉选项。

    Args:
        content: 新报任务页面 content 容器定位器。
        andatag_option: ``#andatagNewReport`` 的选项信息，需包含 value 与 text。
    """
    andatag_wrap = content.locator(ANDATAG_WRAP_SELECTOR)
    andatag_wrap.wait_for(state="visible", timeout=10000)
    andatag_form = andatag_wrap.locator(f"select#{ANDATAG_SELECT_ID} ~ .layui-form-select")
    open_layui_select(andatag_form)

    option_el = andatag_form.locator("dl.layui-anim dd").get_by_text(andatag_option["text"], exact=True)
    option_el.wait_for(state="visible", timeout=5000)
    option_el.click(force=True)
    print(f"  已设置 ANDA 细分: value={andatag_option['value']!r}, text={andatag_option['text']!r}")


def run_review_task_queries_for_public_type(
    content: Locator,
    page: Page,
    public_type_option: dict[str, str],
    task_options: list[dict[str, str]],
) -> None:
    """按审评任务分类遍历并点击查询（化药 ANDA 时嵌套 andatag）。"""
    for task_option in task_options:
        set_review_task_type_option(content, public_type_option, task_option)
        if (
            public_type_option["text"] == PUBLIC_TYPE_TEXT_HUAYAO
            and task_option["value"] == REVIEW_TASK_VALUE_ANDA
        ):
            andatag_options = get_andatag_new_report_options(content)
            print("  ANDA 细分 (andatagNewReport) 下拉选项:")
            for andatag_opt in andatag_options:
                print(
                    f"    value={andatag_opt['value']!r}, text={andatag_opt['text']!r}"
                )
            for andatag_opt in andatag_options:
                set_andatag_new_report_option(content, andatag_opt)
                click_new_report_search_button(content, page)
        else:
            click_new_report_search_button(content, page)


def click_new_report_search_button(content: Locator, page: Page, timeout_ms: int = PAGE_TIMEOUT_MS) -> None:
    """点击新报任务公示查询按钮，并监听 getNewTaskList 接口响应。

    Args:
        content: 新报任务页面 content 容器定位器。
        page: Playwright 页面对象。
        timeout_ms: 等待接口响应超时时间，单位毫秒。

    Returns:
        None。收到并解析 ``getNewTaskList`` 响应后打印点击成功信息。
    """
    search_btn = content.locator("button.searchBtn[onclick*=\"getNewReportList('xb')\"]")
    search_btn.wait_for(state="attached", timeout=10000)

    print("  正在点击新报任务查询按钮并监听 getNewTaskList 响应...")
    with page.expect_response(NEW_TASK_LIST_API, timeout=timeout_ms) as response_info:
        search_btn.click(force=True)

    response = response_info.value
    response.json()
    print(f"  查询接口 HTTP 状态: {response.status}")
    print("  已点击新报任务查询按钮, 已收到 getNewTaskList 响应")


def main() -> None:
    """打开目标链接，收到 getNewTaskList 响应后等待手动关闭。"""
    browser_config = create_test_browser_config()

    print(f"  目标 URL: {TARGET_URL or '(待手动填写)'}")
    print("  无头模式: %s" % browser_config.headless)
    print("-" * 60)

    with sync_playwright() as playwright:
        browser = create_browser(playwright, browser_config)
        print("  浏览器实例已创建")
        context = create_browser_context(browser, browser_config)
        print("  浏览器上下文已创建")
        page = create_browser_page(context)
        print("  页面已初始化")

        open_url_and_wait_new_task_list(page, TARGET_URL)
        page.wait_for_load_state("domcontentloaded", timeout=PAGE_TIMEOUT_MS)
        page.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
        print("  页面加载完成")

        print("-" * 60)
        content = page.locator(f"#{CONTENT_ID}")
        content.wait_for(state="attached", timeout=10000)
        print("  容器已加载")

        print("-" * 60)
        options = get_public_type_options(content)
        print("  公示类型下拉选项:")
        for option in options:
            print(f"    value={option['value']!r}, text={option['text']!r}")

        for option in options:
            print("-" * 60)
            set_public_type_option(content, option)

            if option["text"] == PUBLIC_TYPE_TEXT_SHENGWU:
                drug_options = get_drugtype_new_report_options(content)
                print("  药品类型 (drugtypeNewReport) 下拉选项:")
                for drug_opt in drug_options:
                    print(f"    value={drug_opt['value']!r}, text={drug_opt['text']!r}")
                for drug_opt in drug_options:
                    print("-" * 60)
                    set_drugtype_new_report_option(content, drug_opt)
                    task_options = get_review_task_type_options(content, option)
                    print("  审评任务分类下拉选项:")
                    for task_option in task_options:
                        print(
                            f"    value={task_option['value']!r}, text={task_option['text']!r}"
                        )
                    run_review_task_queries_for_public_type(
                        content, page, option, task_options
                    )
                continue

            task_options = get_review_task_type_options(content, option)
            print("  审评任务分类下拉选项:")
            for task_option in task_options:
                print(f"    value={task_option['value']!r}, text={task_option['text']!r}")
            run_review_task_queries_for_public_type(content, page, option, task_options)

        print("-" * 60)
        print("  按 Enter 关闭浏览器...")
        input()
        context.close()
        browser.close()
        print("  浏览器已关闭")


if __name__ == "__main__":
    print("=" * 60)
    print("  CDE 新报任务列表页面测试")
    print("=" * 60)
    try:
        main()
    except ValueError as exc:
        sys.stderr.write(f"\n  {exc}\n")
        sys.exit(1)
    except KeyboardInterrupt:
        sys.stderr.write("\n  用户中断\n")
        sys.exit(1)
