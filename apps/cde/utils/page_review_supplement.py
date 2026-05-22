"""CDE 补充资料任务公示：切换标签、遍历公示类型与部门并拉取 getNewTaskList（fb）数据。"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from typing import Any

from playwright.sync_api import Locator, Page, TimeoutError as PlaywrightTimeoutError, sync_playwright

from apps.cde.utils.page_accept import content_id_from_url
from apps.cde.utils.page_review_new import open_url_and_wait_new_task_list
from common.browser import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page

NEW_TASK_LIST_API = "https://www.cde.org.cn/main/xxgk/getNewTaskList*"
ADD_INFO_FORM_SELECTOR = "[lay-filter='addInfoForm']"
DEPARTMENT_WRAPPER_BY_PUBLIC_TYPE_TEXT = {
    "化药审评序列公示": "departmentAddInfoHy",
    "中药审评序列公示": "departmentAddInfoZy",
    "生物制品审评序列公示": "departmentAddInfoSw",
}
PUBLIC_TYPE_TEXT_HUAYAO = "化药审评序列公示"
PUBLIC_TYPE_TEXT_ZHONGYAO = "中药审评序列公示"
PUBLIC_TYPE_TEXT_SHENGWU = "生物制品审评序列公示"
PUBLIC_TYPES_WITH_BRANCHTYPE = frozenset({PUBLIC_TYPE_TEXT_HUAYAO, PUBLIC_TYPE_TEXT_ZHONGYAO})
DRUGTYPE_ADD_INFO_WRAP_SELECTOR = ".drugtypeDiv.drugtypeDivAdd"
DRUGTYPE_ADD_INFO_SELECT_ID = "drugtypeAddInfo"
BRANCHTYPE_UI_HY_ZY: dict[str, str] = {
    "container": ".branchtypeDiv",
    "input_name": "branchtype",
}
BRANCHTYPE_UI_BY_PUBLIC_TYPE_TEXT: dict[str, dict[str, str]] = {
    PUBLIC_TYPE_TEXT_HUAYAO: BRANCHTYPE_UI_HY_ZY,
    PUBLIC_TYPE_TEXT_ZHONGYAO: BRANCHTYPE_UI_HY_ZY,
}
BRANCH_TYPE_FIXED_OPTIONS: list[dict[str, str]] = [
    {"value": "综合", "text": "综合"},
    {"value": "专业", "text": "专业"},
]


def _parse_new_task_list_records_from_response(response: Any) -> list[dict[str, Any]]:
    """解析 getNewTaskList 响应体中的记录列表。

    仅支持 ``data`` 为对象数组：``{"code":200,"data":[{...},...]}``。"""
    try:
        body = response.json()
    except Exception:
        return []
    if not isinstance(body, dict):
        return []
    data = body.get("data")
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)]
    return []


def switch_to_add_info_tab(content: Locator, page: Page, *, timeout_ms: int, logger: logging.Logger) -> None:
    """切换到「补充资料任务公示」选项卡。

    Args:
        content: 列表页 content 根定位器。
        page: Playwright 页面对象。
        timeout_ms: 等待超时（毫秒）。
        logger: 日志器。
    """
    tab_title = content.locator("div.layui-tab.layui-tab-card ul.layui-tab-title")
    tab_title.wait_for(state="attached", timeout=10000)
    add_tab = tab_title.locator("li[lay-id='addInfo']")
    add_tab.wait_for(state="visible", timeout=10000)
    add_tab.click(force=True)
    logger.info("  已切换到「补充资料任务公示」标签")
    page.wait_for_load_state("networkidle", timeout=timeout_ms)
    add_panel = content.locator(".layui-tab-item.layui-show [lay-filter='addInfoForm']")
    add_panel.wait_for(state="visible", timeout=10000)


def add_info_form(content: Locator) -> Locator:
    """返回补充资料表单根节点 ``lay-filter=addInfoForm``。"""
    return content.locator(ADD_INFO_FORM_SELECTOR)


def open_layui_select(select_form: Locator) -> None:
    """展开 layui 渲染后的下拉框。"""
    select_form.wait_for(state="visible", timeout=10000)
    select_form.click(force=True)

    dropdown = select_form.locator("dl.layui-anim")
    try:
        dropdown.wait_for(state="visible", timeout=1000)
    except PlaywrightTimeoutError:
        select_form.evaluate("node => node.classList.add('layui-form-selected')")
        dropdown.wait_for(state="visible", timeout=5000)


def get_public_type_add_options(content: Locator) -> list[dict[str, str]]:
    """读取 ``#splxtypeAdd`` 公示类型选项。"""
    root = add_info_form(content)
    root.wait_for(state="visible", timeout=10000)
    splx_select = root.locator("select#splxtypeAdd")
    splx_select.wait_for(state="attached", timeout=10000)
    options = splx_select.locator("option").evaluate_all(
        "nodes => nodes.map(n => ({ value: n.value, text: n.textContent?.trim() || '' }))"
    )
    return options


def set_public_type_add_option(content: Locator, option: dict[str, str], logger: logging.Logger) -> None:
    """设置补充资料公示类型 layui 下拉。"""
    root = add_info_form(content)
    splx_form = root.locator("select#splxtypeAdd ~ .layui-form-select")
    open_layui_select(splx_form)

    option_el = splx_form.locator("dl.layui-anim dd").get_by_text(option["text"], exact=True)
    option_el.wait_for(state="visible", timeout=5000)
    option_el.click(force=True)
    logger.info("  已设置补充资料公示类型: %r", option.get("text"))


def get_drugtype_add_info_options(content: Locator) -> list[dict[str, str]]:
    """读取生物制品 ``#drugtypeAddInfo`` 选项。"""
    root = add_info_form(content)
    drug_wrap = root.locator(DRUGTYPE_ADD_INFO_WRAP_SELECTOR)
    drug_wrap.wait_for(state="visible", timeout=10000)
    drug_select = drug_wrap.locator(f"select#{DRUGTYPE_ADD_INFO_SELECT_ID}")
    drug_select.wait_for(state="attached", timeout=10000)
    options = drug_select.locator("option").evaluate_all(
        "nodes => nodes.map(n => ({ value: n.value, text: n.textContent?.trim() || '' }))"
    )
    return options


def set_drugtype_add_info_option(content: Locator, drug_option: dict[str, str], logger: logging.Logger) -> None:
    """设置 ``#drugtypeAddInfo`` layui 下拉。"""
    root = add_info_form(content)
    drug_wrap = root.locator(DRUGTYPE_ADD_INFO_WRAP_SELECTOR)
    drug_wrap.wait_for(state="visible", timeout=10000)
    drug_form = drug_wrap.locator(f"select#{DRUGTYPE_ADD_INFO_SELECT_ID} ~ .layui-form-select")
    open_layui_select(drug_form)

    option_el = drug_form.locator("dl.layui-anim dd").get_by_text(drug_option["text"], exact=True)
    option_el.wait_for(state="visible", timeout=5000)
    option_el.click(force=True)
    logger.info("  已设置补充资料药品类型: %r", drug_option.get("text"))


def click_add_info_search_button(
    content: Locator,
    page: Page,
    *,
    timeout_ms: int,
) -> list[dict[str, Any]]:
    """点击补充资料查询按钮并返回 getNewTaskList 的 records。"""
    root = add_info_form(content)
    search_btn = root.locator("button.searchBtn[onclick*=\"getNewReportList('fb')\"]")
    search_btn.wait_for(state="attached", timeout=10000)

    with page.expect_response(NEW_TASK_LIST_API, timeout=timeout_ms) as response_info:
        search_btn.click(force=True)

    response = response_info.value
    return _parse_new_task_list_records_from_response(response)


def get_department_add_info_options(content: Locator, public_type_option: dict[str, str]) -> list[dict[str, str]]:
    """按公示类型读取审评部门下拉选项。"""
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
    """点击综合/专业 layui 单选外观。"""
    ui = BRANCHTYPE_UI_BY_PUBLIC_TYPE_TEXT.get(public_type_option["text"])
    if ui is None:
        raise ValueError(f"未配置综合/专业单选区域: {public_type_option['text']!r}")

    root = add_info_form(content)
    branch_wrap = root.locator(ui["container"])
    branch_wrap.wait_for(state="visible", timeout=10000)
    value = branch_option["value"]
    skin_index_by_value = {"综合": 0, "专业": 1}
    skin_index = skin_index_by_value.get(value)
    if skin_index is None:
        raise ValueError(f"未知的综合/专业取值: {value!r}")

    radio_skin = branch_wrap.locator("div.layui-form-radio").nth(skin_index)
    radio_skin.wait_for(state="visible", timeout=5000)
    radio_skin.click(force=True)


def set_department_add_info_option(
    content: Locator,
    public_type_option: dict[str, str],
    dept_option: dict[str, str],
) -> None:
    """设置审评部门 layui 下拉。"""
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


def collect_department_search_batches(
    content: Locator,
    page: Page,
    public_type_option: dict[str, str],
    *,
    type_label: str,
    review_branch: str = "",
    timeout_ms: int,
    logger: logging.Logger,
) -> Iterator[tuple[dict[str, str], list[dict[str, Any]]]]:
    """依次选择审评部门并查询；每完成一次 getNewTaskList（fb）即 yield 一次结果。

    ``review_branch`` 为综合/专业（化药、中药补充资料）；其它公示类型传空字符串。
    """
    pub_text = public_type_option["text"]
    dept_options = get_department_add_info_options(content, public_type_option)
    for dept in dept_options:
        if dept.get("value") == "DEFAULT":
            continue
        set_department_add_info_option(content, public_type_option, dept)
        records = click_add_info_search_button(content, page, timeout_ms=timeout_ms)
        ctx = {
            "publicity_type": pub_text,
            "review_department": dept["text"],
            "review_branch": review_branch,
            "type_label": type_label,
        }
        logger.info(
            "  补充资料查询完成: 公示=%s 类型维度=%s 综合专业=%s 部门=%s records=%d",
            pub_text,
            type_label,
            review_branch or "—",
            dept["text"],
            len(records),
        )
        yield (ctx, records)


def scrape_review_supplement_list_batches(
    browser_config: BrowserConfig,
    target_url: str,
    *,
    logger: logging.Logger,
) -> Iterator[tuple[dict[str, str], list[dict[str, Any]]]]:
    """切换补充资料标签并按流程遍历；每完成一次补充资料查询接口即 yield 一次。

    调用方可在每次迭代后立即写库，无需在内存中攒齐全部批次。

    Args:
        browser_config: 浏览器配置。
        target_url: 列表页 URL。
        logger: 日志器。

    Yields:
        每项为 ``({"publicity_type","review_department","review_branch","type_label"}, records)``。
    """
    url = (target_url or "").strip()
    if not url:
        raise ValueError("target_url 为空")

    content_id = content_id_from_url(url)
    if not content_id:
        raise ValueError(f"无法从 URL 解析 content 容器 id: {url!r}")

    timeout_ms = int(getattr(browser_config, "page_timeout", 60000) or 60000)

    with sync_playwright() as playwright:
        browser = create_browser(playwright, browser_config)
        context = create_browser_context(browser, browser_config)
        page = create_browser_page(context)
        try:
            open_url_and_wait_new_task_list(page, url, timeout_ms=timeout_ms, logger=logger)
            page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
            page.wait_for_load_state("networkidle", timeout=timeout_ms)

            content = page.locator(f"#{content_id}")
            content.wait_for(state="attached", timeout=10000)

            switch_to_add_info_tab(content, page, timeout_ms=timeout_ms, logger=logger)

            public_options = get_public_type_add_options(content)
            logger.info("  补充资料公示类型选项数: %d", len(public_options))

            for opt in public_options:
                logger.info("-" * 60)
                set_public_type_add_option(content, opt, logger)
                if opt["text"] in PUBLIC_TYPES_WITH_BRANCHTYPE:
                    set_branch_type_add_info_option(content, opt, BRANCH_TYPE_FIXED_OPTIONS[0])
                    for branch in BRANCH_TYPE_FIXED_OPTIONS:
                        set_branch_type_add_info_option(content, opt, branch)
                        yield from collect_department_search_batches(
                            content,
                            page,
                            opt,
                            type_label=branch["text"],
                            review_branch=branch["text"],
                            timeout_ms=timeout_ms,
                            logger=logger,
                        )
                elif opt["text"] == PUBLIC_TYPE_TEXT_SHENGWU:
                    drug_options = get_drugtype_add_info_options(content)
                    for drug_opt in drug_options:
                        set_drugtype_add_info_option(content, drug_opt, logger)
                        yield from collect_department_search_batches(
                            content,
                            page,
                            opt,
                            type_label=drug_opt["text"],
                            review_branch="",
                            timeout_ms=timeout_ms,
                            logger=logger,
                        )
                else:
                    yield from collect_department_search_batches(
                        content,
                        page,
                        opt,
                        type_label="—",
                        review_branch="",
                        timeout_ms=timeout_ms,
                        logger=logger,
                    )
        finally:
            context.close()
            browser.close()
