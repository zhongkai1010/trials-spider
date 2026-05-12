"""打开 CDE 审评任务公示页，切换到「补充资料任务公示」标签并遍历筛选与查询。

使用 common.browser_sync 公共模块，与 ``3_review_new/test_open_review_new_list.py`` 相同列表页链接；
首次加载监听 ``getNewTaskList``。补充资料面板内循环公示类型；化药、中药均先循环同一行综合/专业单选
（``.branchtypeDiv`` / ``name='branchtype'``），再循环审评部门查询；生物制品先读取 ``#drugtypeAddInfo``
（``.drugtypeDivAdd``）药品类型并逐项设置，再在每种药品类型下循环审评部门查询。
每次查询监听 ``/main/xxgk/getNewTaskList``（含查询参数时同样匹配）。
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

ADD_INFO_FORM_SELECTOR = "[lay-filter='addInfoForm']"
DEPARTMENT_WRAPPER_BY_PUBLIC_TYPE_TEXT = {
    "化药审评序列公示": "departmentAddInfoHy",
    "中药审评序列公示": "departmentAddInfoZy",
    "生物制品审评序列公示": "departmentAddInfoSw",
}
PUBLIC_TYPE_TEXT_HUAYAO = "化药审评序列公示"
PUBLIC_TYPE_TEXT_ZHONGYAO = "中药审评序列公示"
PUBLIC_TYPE_TEXT_SHENGWU = "生物制品审评序列公示"
PUBLIC_TYPES_WITH_BRANCHTYPE = frozenset(
    {PUBLIC_TYPE_TEXT_HUAYAO, PUBLIC_TYPE_TEXT_ZHONGYAO}
)
DRUGTYPE_ADD_INFO_WRAP_SELECTOR = ".drugtypeDiv.drugtypeDivAdd"
DRUGTYPE_ADD_INFO_SELECT_ID = "drugtypeAddInfo"
BRANCHTYPE_UI_HY_ZY: dict[str, str] = {
    "container": ".branchtypeDiv",
    "input_name": "branchtype",
}
BRANCHTYPE_UI_BY_PUBLIC_TYPE_TEXT: dict[str, dict[str, str]] = {
    PUBLIC_TYPE_TEXT_HUAYAO: BRANCHTYPE_UI_HY_ZY,
    # 与化药共用可见的 .branchtypeDiv；branchtypeSw 在 .drugtypeDivAdd 内，该列选中药时常仍为隐藏
    PUBLIC_TYPE_TEXT_ZHONGYAO: BRANCHTYPE_UI_HY_ZY,
}
BRANCH_TYPE_FIXED_OPTIONS: list[dict[str, str]] = [
    {"value": "综合", "text": "综合"},
    {"value": "专业", "text": "专业"},
]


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


def switch_to_add_info_tab(content: Locator, page: Page) -> None:
    """在 content 内点击 layui 选项卡「补充资料任务公示」。

    与页面中 ``ul.layui-tab-title`` 下 ``lay-id="addInfo"`` 的 ``li`` 一致；切换后等待
    ``lay-filter="addInfoForm"`` 所在面板可见。

    Args:
        content: 列表页 content 容器定位器。
        page: Playwright 页面对象。
    """
    tab_title = content.locator("div.layui-tab.layui-tab-card ul.layui-tab-title")
    tab_title.wait_for(state="attached", timeout=10000)
    add_tab = tab_title.locator("li[lay-id='addInfo']")
    add_tab.wait_for(state="visible", timeout=10000)
    add_tab.click(force=True)
    print("  已切换到「补充资料任务公示」标签")
    page.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
    add_panel = content.locator(".layui-tab-item.layui-show [lay-filter='addInfoForm']")
    add_panel.wait_for(state="visible", timeout=10000)


def add_info_form(content: Locator) -> Locator:
    """补充资料表单根节点定位器。

    Args:
        content: 列表页 content 容器定位器。

    Returns:
        ``lay-filter="addInfoForm"`` 的表单容器定位器。
    """
    return content.locator(ADD_INFO_FORM_SELECTOR)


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


def get_public_type_add_options(content: Locator) -> list[dict[str, str]]:
    """获取补充资料面板内 ``#splxtypeAdd`` 公示类型下拉选项。

    Args:
        content: 列表页 content 容器定位器。

    Returns:
        公示类型下拉框中的选项列表，每项包含 value 与 text。
    """
    root = add_info_form(content)
    root.wait_for(state="visible", timeout=10000)
    splx_select = root.locator("select#splxtypeAdd")
    splx_select.wait_for(state="attached", timeout=10000)
    options = splx_select.locator("option").evaluate_all(
        "nodes => nodes.map(n => ({ value: n.value, text: n.textContent?.trim() || '' }))"
    )
    return options


def set_public_type_add_option(content: Locator, option: dict[str, str]) -> None:
    """在补充资料面板内设置 ``#splxtypeAdd`` 公示类型 layui 下拉。

    Args:
        content: 列表页 content 容器定位器。
        option: ``#splxtypeAdd`` 的选项信息，需包含 value 与 text。
    """
    root = add_info_form(content)
    splx_form = root.locator("select#splxtypeAdd ~ .layui-form-select")
    open_layui_select(splx_form)

    option_el = splx_form.locator("dl.layui-anim dd").get_by_text(option["text"], exact=True)
    option_el.wait_for(state="visible", timeout=5000)
    option_el.click(force=True)


def get_drugtype_add_info_options(content: Locator) -> list[dict[str, str]]:
    """获取补充资料面板内生物制品场景下 ``#drugtypeAddInfo`` 下拉选项。

    须在已选择「生物制品审评序列公示」且 ``.drugtypeDivAdd`` 可见后调用。

    Args:
        content: 列表页 content 容器定位器。

    Returns:
        药品类型下拉框中的选项列表，每项包含 value 与 text。
    """
    root = add_info_form(content)
    drug_wrap = root.locator(DRUGTYPE_ADD_INFO_WRAP_SELECTOR)
    drug_wrap.wait_for(state="visible", timeout=10000)
    drug_select = drug_wrap.locator(f"select#{DRUGTYPE_ADD_INFO_SELECT_ID}")
    drug_select.wait_for(state="attached", timeout=10000)
    options = drug_select.locator("option").evaluate_all(
        "nodes => nodes.map(n => ({ value: n.value, text: n.textContent?.trim() || '' }))"
    )
    return options


def set_drugtype_add_info_option(content: Locator, drug_option: dict[str, str]) -> None:
    """在补充资料面板内设置 ``#drugtypeAddInfo`` layui 下拉。

    Args:
        content: 列表页 content 容器定位器。
        drug_option: 药品类型选项，需包含 value 与 text（与 ``dd`` 展示文案一致）。
    """
    root = add_info_form(content)
    drug_wrap = root.locator(DRUGTYPE_ADD_INFO_WRAP_SELECTOR)
    drug_wrap.wait_for(state="visible", timeout=10000)
    drug_form = drug_wrap.locator(f"select#{DRUGTYPE_ADD_INFO_SELECT_ID} ~ .layui-form-select")
    open_layui_select(drug_form)

    option_el = drug_form.locator("dl.layui-anim dd").get_by_text(drug_option["text"], exact=True)
    option_el.wait_for(state="visible", timeout=5000)
    option_el.click(force=True)


def click_add_info_search_button(
    content: Locator,
    page: Page,
    *,
    public_type_text: str,
    branch_type_label: str | None,
    department_text: str,
    drug_type_label: str | None = None,
    timeout_ms: int = PAGE_TIMEOUT_MS,
) -> None:
    """在补充资料面板内点击查询，并监听 getNewTaskList 响应；打印单行结果摘要。

    与 ``content.html`` 中 ``getNewReportList('fb')`` 的查询按钮一致。

    Args:
        content: 列表页 content 容器定位器。
        page: Playwright 页面对象。
        public_type_text: 当前公示类型展示文案。
        branch_type_label: 综合/专业文案；无分支类型（如生物制品）时传 ``None``，日志显示为「—」。
        department_text: 当前审评部门展示文案。
        drug_type_label: 生物制品时当前药品类型展示文案；非该场景传 ``None``，日志显示为「—」。
        timeout_ms: 等待接口响应超时时间，单位毫秒。

    Returns:
        None。每条查询输出一行：公示类型、药品类型、分支类型、审评部门、查询结果。
    """
    root = add_info_form(content)
    search_btn = root.locator("button.searchBtn[onclick*=\"getNewReportList('fb')\"]")
    search_btn.wait_for(state="attached", timeout=10000)

    with page.expect_response(NEW_TASK_LIST_API, timeout=timeout_ms) as response_info:
        search_btn.click(force=True)

    response = response_info.value
    response.json()
    branch_line = branch_type_label if branch_type_label else "—"
    drug_line = drug_type_label if drug_type_label else "—"
    if response.status == 200:
        status_text = "查询请求成功"
    else:
        status_text = f"查询请求失败（HTTP {response.status}）"
    print(
        f"  公示类型：{public_type_text} | 药品类型：{drug_line} | 分支类型：{branch_line} | "
        f"审评部门：{department_text} | {status_text}"
    )


def get_department_add_info_options(
    content: Locator,
    public_type_option: dict[str, str],
) -> list[dict[str, str]]:
    """按公示类型读取当前可见的审评部门下拉选项。

    公示类型与审评部门容器对应关系（与 ``content.html`` 一致）：
    化药审评序列公示 -> ``#departmentAddInfoHy``；中药审评序列公示 -> ``#departmentAddInfoZy``；
    生物制品审评序列公示 -> ``#departmentAddInfoSw``。部门下拉为 ``select[name='department']``。

    Args:
        content: 列表页 content 容器定位器。
        public_type_option: 公示类型选项，需包含 ``text``（与页面展示文案一致）。

    Returns:
        当前审评部门下拉框中的选项列表，每项包含 value 与 text。
    """
    public_type_text = public_type_option["text"]
    wrapper_id = DEPARTMENT_WRAPPER_BY_PUBLIC_TYPE_TEXT.get(public_type_text)
    if wrapper_id is None:
        raise ValueError(f"未配置公示类型对应的审评部门容器: {public_type_text}")

    root = add_info_form(content)
    dept_wrap = root.locator(f"#{wrapper_id}")
    dept_wrap.wait_for(state="visible", timeout=10000)
    dept_select = dept_wrap.locator("select[name='department']")
    dept_select.wait_for(state="attached", timeout=10000)
    options = dept_select.locator("option").evaluate_all(
        "nodes => nodes.map(n => ({ value: n.value, text: n.textContent?.trim() || '' }))"
    )
    return options


def set_branch_type_add_info_option(
    content: Locator,
    public_type_option: dict[str, str],
    branch_option: dict[str, str],
) -> None:
    """点击 layui 渲染的综合/专业单选（化药与中药均使用 ``branchtype`` 所在行）。

    ``content.html`` 中 ``.branchtypeDiv`` 内顺序为：``input``+``div.layui-form-radio``（综合）、
    再 ``input``+``div.layui-form-radio``（专业）。原生 ``input`` 常被 layui 隐藏，应对可见的
    ``div.layui-form-radio`` 按顺序点击，以保证 layui 选中态与 ``layui-form-radioed`` 切换。

    Args:
        content: 列表页 content 容器定位器。
        public_type_option: 公示类型选项，``text`` 须为化药或中药审评序列公示文案。
        branch_option: 须含 ``value``（``综合`` 或 ``专业``），与页面 ``input`` 一致。
    """
    ui = BRANCHTYPE_UI_BY_PUBLIC_TYPE_TEXT.get(public_type_option["text"])
    if ui is None:
        raise ValueError(
            f"未配置综合/专业单选区域: {public_type_option['text']!r}"
        )

    root = add_info_form(content)
    branch_wrap = root.locator(ui["container"])
    branch_wrap.wait_for(state="visible", timeout=10000)
    value = branch_option["value"]
    skin_index_by_value = {"综合": 0, "专业": 1}
    skin_index = skin_index_by_value.get(value)
    if skin_index is None:
        raise ValueError(f"未知的综合/专业取值: {value!r}")

    radio_skins = branch_wrap.locator("div.layui-form-radio")
    radio_skin = radio_skins.nth(skin_index)
    radio_skin.wait_for(state="visible", timeout=5000)
    radio_skin.click(force=True)


def set_department_add_info_option(
    content: Locator,
    public_type_option: dict[str, str],
    dept_option: dict[str, str],
) -> None:
    """在补充资料面板内设置审评部门 layui 下拉。

    Args:
        content: 列表页 content 容器定位器。
        public_type_option: 当前公示类型选项，需包含 ``text``。
        dept_option: 审评部门选项，需包含 value 与 text（与 ``dd`` 展示文案一致）。
    """
    public_type_text = public_type_option["text"]
    wrapper_id = DEPARTMENT_WRAPPER_BY_PUBLIC_TYPE_TEXT.get(public_type_text)
    if wrapper_id is None:
        raise ValueError(f"未配置公示类型对应的审评部门容器: {public_type_text}")

    root = add_info_form(content)
    dept_wrap = root.locator(f"#{wrapper_id}")
    dept_wrap.wait_for(state="visible", timeout=10000)
    dept_form = dept_wrap.locator("select[name='department'] ~ .layui-form-select")
    open_layui_select(dept_form)

    option_el = dept_form.locator("dl.layui-anim dd").get_by_text(dept_option["text"], exact=True)
    option_el.wait_for(state="visible", timeout=5000)
    option_el.click(force=True)


def run_department_search_loop(
    content: Locator,
    page: Page,
    public_type_option: dict[str, str],
    branch_option: dict[str, str] | None = None,
    *,
    drug_type_label: str | None = None,
) -> None:
    """读取审评部门选项并依次设置、点击查询；每条查询后打印一行摘要。

    Args:
        content: 列表页 content 容器定位器。
        page: Playwright 页面对象。
        public_type_option: 公示类型选项。
        branch_option: 化药/中药时的综合或专业选项；生物制品等无分支时省略或传 ``None``。
        drug_type_label: 生物制品时已选中的药品类型展示文案；其它公示类型传 ``None``。
    """
    dept_options = get_department_add_info_options(content, public_type_option)
    public_type_text = public_type_option["text"]
    branch_label = branch_option["text"] if branch_option else None
    for dept in dept_options:
        if dept.get("value") == "DEFAULT":
            continue
        set_department_add_info_option(content, public_type_option, dept)
        click_add_info_search_button(
            content,
            page,
            public_type_text=public_type_text,
            branch_type_label=branch_label,
            department_text=dept["text"],
            drug_type_label=drug_type_label,
        )


def main() -> None:
    """打开列表页，切换补充资料后循环公示类型；化药/中药嵌套综合/专业再跑审评部门；生物制品先循环药品类型再跑审评部门。"""
    browser_config = create_test_browser_config()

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

        open_url_and_wait_new_task_list(page, TARGET_URL)
        page.wait_for_load_state("domcontentloaded", timeout=PAGE_TIMEOUT_MS)
        page.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
        print("  页面加载完成")

        print("-" * 60)
        content = page.locator(f"#{CONTENT_ID}")
        content.wait_for(state="attached", timeout=10000)
        print(f"  已定位 content: #{CONTENT_ID}")

        print("-" * 60)
        switch_to_add_info_tab(content, page)

        print("-" * 60)
        public_options = get_public_type_add_options(content)
        print("  补充资料-公示类型 (splxtypeAdd) 下拉选项:")
        for opt in public_options:
            print(f"    value={opt['value']!r}, text={opt['text']!r}")

        for opt in public_options:
            print("-" * 60)
            set_public_type_add_option(content, opt)
            if opt["text"] in PUBLIC_TYPES_WITH_BRANCHTYPE:
                set_branch_type_add_info_option(
                    content, opt, BRANCH_TYPE_FIXED_OPTIONS[0]
                )
                for branch in BRANCH_TYPE_FIXED_OPTIONS:
                    set_branch_type_add_info_option(content, opt, branch)
                    run_department_search_loop(
                        content, page, opt, branch_option=branch
                    )
            elif opt["text"] == PUBLIC_TYPE_TEXT_SHENGWU:
                drug_options = get_drugtype_add_info_options(content)
                print("  补充资料-药品类型 (drugtypeAddInfo) 下拉选项:")
                for drug_opt in drug_options:
                    print(f"    value={drug_opt['value']!r}, text={drug_opt['text']!r}")
                for drug_opt in drug_options:
                    set_drugtype_add_info_option(content, drug_opt)
                    run_department_search_loop(
                        content,
                        page,
                        opt,
                        drug_type_label=drug_opt["text"],
                    )
            else:
                run_department_search_loop(content, page, opt)

        print("-" * 60)
        print("  按 Enter 关闭浏览器...")
        input()
        context.close()
        browser.close()
        print("  浏览器已关闭")


if __name__ == "__main__":
    print("=" * 60)
    print("  CDE 补充资料任务公示（化药/中药 综合专业 + 生物制品药品类型 + 审评部门 + 查询）测试")
    print("=" * 60)
    try:
        main()
    except ValueError as exc:
        sys.stderr.write(f"\n  {exc}\n")
        sys.exit(1)
    except KeyboardInterrupt:
        sys.stderr.write("\n  用户中断\n")
        sys.exit(1)
