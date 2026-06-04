"""CDE 新报品种公示列表页：打开列表、遍历公示类型与审评任务分类并拉取 getNewTaskList 数据。"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from typing import Any

from playwright.sync_api import Locator, Page, TimeoutError as PlaywrightTimeoutError, sync_playwright

from apps.cde.utils.page_accept import content_id_from_url
from common.browser import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page

# 列表页「查询」触发的 XHR，与首次加载共用
NEW_TASK_LIST_API = "https://www.cde.org.cn/main/xxgk/getNewTaskList*"
# 公示类型文案 →（审评任务区块、原生 select#id）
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
        # 仅支持 data 为对象数组，非数组则视为无记录
        return [r for r in data if isinstance(r, dict)]
    return []


def open_url_and_wait_new_task_list(
    page: Page,
    target_url: str,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> None:
    """打开目标链接并等待首次 getNewTaskList 响应。

    Args:
        page: Playwright 页面对象。
        target_url: CDE 列表页完整 URL。
        timeout_ms: 页面与接口等待超时（毫秒）。
        logger: 日志器。
    """
    url = target_url.strip()
    if not url:
        raise ValueError("target_url 为空，无法打开新报品种公示页")

    logger.info("  正在加载页面并监听 getNewTaskList 首次响应...")
    # 须在 goto 前挂监听，否则漏首包
    with page.expect_response(NEW_TASK_LIST_API, timeout=timeout_ms) as first_response_info:
        page.goto(url, timeout=timeout_ms)

    response = first_response_info.value
    # 预热解析，失败也不影响后续点击查询
    _parse_new_task_list_records_from_response(response)
    logger.info("  首次 getNewTaskList HTTP 状态: {}", response.status)


def get_public_type_options(content: Locator) -> list[dict[str, str]]:
    """读取新报任务公示 ``#splxtype`` 下拉选项。

    Args:
        content: 列表页 ``content_*`` 根定位器。

    Returns:
        每项含 ``value``、``text`` 的选项列表。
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
        select_form: 原生 select 后的 ``.layui-form-select`` 定位器。
    """
    select_form.wait_for(state="visible", timeout=10000)
    select_form.click(force=True)

    dropdown = select_form.locator("dl.layui-anim")
    try:
        dropdown.wait_for(state="visible", timeout=1000)
    except PlaywrightTimeoutError:
        # layui 偶发未展开，手动加选中态
        select_form.evaluate("node => node.classList.add('layui-form-selected')")
        dropdown.wait_for(state="visible", timeout=5000)


def set_public_type_option(content: Locator, option: dict[str, str], logger: logging.Logger) -> None:
    """设置新报任务公示类型（layui 下拉）。

    Args:
        content: 列表页 content 根定位器。
        option: 含 ``value``、``text`` 的选项。
        logger: 日志器。
    """
    public_type_form = content.locator("select#splxtype ~ .layui-form-select")
    open_layui_select(public_type_form)

    option_el = public_type_form.locator("dl.layui-anim dd").get_by_text(option["text"], exact=True)
    option_el.wait_for(state="visible", timeout=5000)
    option_el.click(force=True)
    logger.debug("  已设置公示类型: value={} text={}", option.get("value"), option.get("text"))


def get_review_task_type_container(content: Locator, public_type_option: dict[str, str]) -> tuple[Locator, str]:
    """按公示类型返回审评任务分类容器与对应 select 的 id。

    Args:
        content: 列表页 content 根定位器。
        public_type_option: 公示类型选项，需含 ``text``。

    Returns:
        ``(container, select_id)``。

    Raises:
        ValueError: 未配置的公示类型。
    """
    public_type_text = public_type_option["text"]
    # 化药/中药/生物制品三套区块，与 splxtype 联动
    selector_info = REVIEW_TASK_TYPE_SELECTORS.get(public_type_text)
    if selector_info is None:
        raise ValueError(f"未配置公示类型对应的审评任务分类: {public_type_text}")

    container_selector, select_id = selector_info
    container = content.locator(container_selector)
    container.wait_for(state="visible", timeout=10000)
    return container, select_id


def get_review_task_type_options(content: Locator, public_type_option: dict[str, str]) -> list[dict[str, str]]:
    """读取当前公示类型下审评任务分类下拉选项。

    Args:
        content: 列表页 content 根定位器。
        public_type_option: 公示类型选项。

    Returns:
        审评任务分类选项列表。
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
    logger: logging.Logger,
) -> None:
    """设置审评任务分类（layui 下拉）。

    Args:
        content: 列表页 content 根定位器。
        public_type_option: 当前公示类型。
        option: 审评任务分类选项。
        logger: 日志器。
    """
    container, select_id = get_review_task_type_container(content, public_type_option)
    task_type_form = container.locator(f"select#{select_id} ~ .layui-form-select")
    open_layui_select(task_type_form)

    option_el = task_type_form.locator("dl.layui-anim dd").get_by_text(option["text"], exact=True)
    option_el.wait_for(state="visible", timeout=5000)
    option_el.click(force=True)
    logger.debug("  已设置审评任务分类: value={} text={}", option.get("value"), option.get("text"))


def get_drugtype_new_report_options(content: Locator) -> list[dict[str, str]]:
    """读取生物制品场景 ``#drugtypeNewReport`` 下拉选项。

    Args:
        content: 列表页 content 根定位器。

    Returns:
        药品类型选项列表。
    """
    drug_wrap = content.locator(DRUGTYPE_WRAP_SELECTOR)
    drug_wrap.wait_for(state="visible", timeout=10000)
    drug_select = drug_wrap.locator(f"select#{DRUGTYPE_SELECT_ID}")
    drug_select.wait_for(state="attached", timeout=10000)
    options = drug_select.locator("option").evaluate_all(
        "nodes => nodes.map(n => ({ value: n.value, text: n.textContent?.trim() || '' }))"
    )
    return options


def set_drugtype_new_report_option(content: Locator, drug_option: dict[str, str], logger: logging.Logger) -> None:
    """设置生物制品药品类型 layui 下拉。

    Args:
        content: 列表页 content 根定位器。
        drug_option: 药品类型选项。
        logger: 日志器。
    """
    drug_wrap = content.locator(DRUGTYPE_WRAP_SELECTOR)
    drug_wrap.wait_for(state="visible", timeout=10000)
    drug_form = drug_wrap.locator(f"select#{DRUGTYPE_SELECT_ID} ~ .layui-form-select")
    open_layui_select(drug_form)

    option_el = drug_form.locator("dl.layui-anim dd").get_by_text(drug_option["text"], exact=True)
    option_el.wait_for(state="visible", timeout=5000)
    option_el.click(force=True)
    logger.debug("  已设置药品类型: value={} text={}", drug_option.get("value"), drug_option.get("text"))


def get_andatag_new_report_options(content: Locator) -> list[dict[str, str]]:
    """读取化药 ANDA 场景 ``#andatagNewReport`` 下拉选项。

    Args:
        content: 列表页 content 根定位器。

    Returns:
        ANDA 细分选项列表。
    """
    andatag_wrap = content.locator(ANDATAG_WRAP_SELECTOR)
    andatag_wrap.wait_for(state="visible", timeout=10000)
    andatag_select = andatag_wrap.locator(f"select#{ANDATAG_SELECT_ID}")
    andatag_select.wait_for(state="attached", timeout=10000)
    options = andatag_select.locator("option").evaluate_all(
        "nodes => nodes.map(n => ({ value: n.value, text: n.textContent?.trim() || '' }))"
    )
    return options


def set_andatag_new_report_option(content: Locator, andatag_option: dict[str, str], logger: logging.Logger) -> None:
    """设置 ANDA 细分 layui 下拉。

    Args:
        content: 列表页 content 根定位器。
        andatag_option: ANDA 细分选项。
        logger: 日志器。
    """
    andatag_wrap = content.locator(ANDATAG_WRAP_SELECTOR)
    andatag_wrap.wait_for(state="visible", timeout=10000)
    andatag_form = andatag_wrap.locator(f"select#{ANDATAG_SELECT_ID} ~ .layui-form-select")
    open_layui_select(andatag_form)

    option_el = andatag_form.locator("dl.layui-anim dd").get_by_text(andatag_option["text"], exact=True)
    option_el.wait_for(state="visible", timeout=5000)
    option_el.click(force=True)
    logger.debug("  已设置 ANDA 细分: value={} text={}", andatag_option.get("value"), andatag_option.get("text"))


def click_new_report_search_button(
    content: Locator,
    page: Page,
    *,
    combo_summary: str,
    logger: logging.Logger,
    timeout_ms: int,
) -> list[dict[str, Any]]:
    """点击新报查询按钮并返回本次 getNewTaskList 的 records。

    Args:
        content: 列表页 content 根定位器。
        page: Playwright 页面对象。
        combo_summary: 单行日志用的组合条件摘要（公示类型、审评任务分类等）。
        logger: 日志器。
        timeout_ms: 等待接口超时（毫秒）。

    Returns:
        解析得到的 ``records`` 列表。
    """
    # 新报品种「查询」
    search_btn = content.locator("button.searchBtn[onclick*=\"getNewReportList('xb')\"]")
    search_btn.wait_for(state="attached", timeout=10000)

    # 与首次加载同一 URL 模式
    with page.expect_response(NEW_TASK_LIST_API, timeout=timeout_ms) as response_info:
        search_btn.click(force=True)

    response = response_info.value
    # 即本次请求的列表行
    records = _parse_new_task_list_records_from_response(response)
    logger.info(
        "  新报查询 [{}] → HTTP={} records={}",
        combo_summary.strip() or "（条件未命名）",
        response.status,
        len(records),
    )
    return records


def _iter_review_task_queries(
    content: Locator,
    page: Page,
    public_type_option: dict[str, str],
    task_options: list[dict[str, str]],
    *,
    current_drug_label: str | None,
    logger: logging.Logger,
    timeout_ms: int,
) -> Iterator[tuple[dict[str, str], list[dict[str, Any]]]]:
    """按审评任务分类（及 ANDA 细分）执行查询；每完成一次搜索即产出一次接口 records。

    Args:
        content: 列表页 content 根定位器。
        page: Playwright 页面对象。
        public_type_option: 当前公示类型。
        task_options: 审评任务分类选项列表。
        current_drug_label: 生物制品时已选药品类型展示文案；否则为 ``None``。
        logger: 日志器。
        timeout_ms: 接口等待超时（毫秒）。

    Yields:
        ``(context, records)``；``context`` 含 ``publicity_type``、``review_task_class``、
        ``category``（化药 ANDA 时为 ``#andatagNewReport`` 当前选项展示文案，其余场景为空字符串）。
    """
    pub_text = public_type_option["text"]
    for task_option in task_options:
        set_review_task_type_option(content, public_type_option, task_option, logger)
        # 下拉展示文案，与 value（如 ANDA）可能不同
        task_cls_base = task_option["text"]
        if pub_text == PUBLIC_TYPE_TEXT_SHENGWU and current_drug_label:
            # 生物制品：任务分类后附当前药品类型
            review_task_class = f"{task_cls_base}（{current_drug_label}）"
        else:
            review_task_class = task_cls_base

        # 化药且选项值为 ANDA
        if pub_text == PUBLIC_TYPE_TEXT_HUAYAO and task_option["value"] == REVIEW_TASK_VALUE_ANDA:
            # 页面出现 #andatagNewReport 细分，需逐选项点查询
            for andatag_opt in get_andatag_new_report_options(content):
                set_andatag_new_report_option(content, andatag_opt, logger)
                # 入库 review_task_class 固定 ANDA，细分走 category
                rtc = REVIEW_TASK_VALUE_ANDA
                combo = f"公示类型={pub_text}; 审评任务分类={task_cls_base}; ANDA细分={andatag_opt['text']}"
                records = click_new_report_search_button(
                    content,
                    page,
                    combo_summary=combo,
                    logger=logger,
                    timeout_ms=timeout_ms,
                )
                # 对应库表 category
                anda_category = (andatag_opt.get("text") or andatag_opt.get("value") or "").strip()
                yield (
                    {
                        "publicity_type": pub_text,
                        "review_task_class": rtc,
                        "category": anda_category,
                    },
                    records,
                )
            # 本 task_option 已在 ANDA 内层循环处理完
            continue

        combo = f"公示类型={pub_text}; 审评任务分类={review_task_class}"
        records = click_new_report_search_button(
            content,
            page,
            combo_summary=combo,
            logger=logger,
            timeout_ms=timeout_ms,
        )
        # 非化药-ANDA：细分无独立控件，category 由接口字段兜底（见 cde_review_new）
        yield (
            {
                "publicity_type": pub_text,
                "review_task_class": review_task_class,
                "category": "",
            },
            records,
        )


def scrape_review_new_list_batches(
    browser_config: BrowserConfig,
    target_url: str,
    *,
    logger: logging.Logger,
) -> Iterator[tuple[dict[str, str], list[dict[str, Any]]]]:
    """启动浏览器，按流程遍历筛选；每完成一次 getNewTaskList 对应查询即 yield 一次结果。

    调用方可在每次迭代后立即写库，无需在内存中攒齐全部批次。

    Args:
        browser_config: 浏览器与超时等配置（与 worker 配置合并对象一致）。
        target_url: CDE 审评任务公示列表页 URL。
        logger: 日志器。

    Yields:
        每次查询对应 ``({"publicity_type","review_task_class","category"}, records)``。

    Raises:
        ValueError: ``target_url`` 无法解析 content id 时。
    """
    url = (target_url or "").strip()
    if not url:
        raise ValueError("target_url 为空")

    # 列表正文在 #content_xxx 内，与受理品种等页同源规则
    content_id = content_id_from_url(url)
    if not content_id:
        raise ValueError(f"无法从 URL 解析 content 容器 id: {url!r}")

    timeout_ms = int(getattr(browser_config, "page_timeout", 60000) or 60000)

    # 整段抓取在同一会话内；yield 期间浏览器保持打开
    with sync_playwright() as playwright:
        browser = create_browser(playwright, browser_config)
        context = create_browser_context(browser, browser_config)
        page = create_browser_page(context)
        try:
            # 打开列表页，等待内容加载完成
            open_url_and_wait_new_task_list(page, url, timeout_ms=timeout_ms, logger=logger)
            page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
            page.wait_for_load_state("networkidle", timeout=timeout_ms)

            content = page.locator(f"#{content_id}")
            content.wait_for(state="attached", timeout=10000)

            # 公示类型选项
            options = get_public_type_options(content)
            logger.info("  公示类型选项数: {}", len(options))

            # 最外层：splxtype 每一种公示类型
            for option in options:
                logger.info("-" * 60)
                set_public_type_option(content, option, logger)

                # 生物制品多一步：先选药品类型再选审评任务
                if option["text"] == PUBLIC_TYPE_TEXT_SHENGWU:
                    # 生物制品：先选药品类型再选审评任务
                    drug_options = get_drugtype_new_report_options(content)
                    for drug_opt in drug_options:
                        logger.info("-" * 60)
                        set_drugtype_new_report_option(content, drug_opt, logger)
                        # 生物制品：先选药品类型再选审评任务
                        task_options = get_review_task_type_options(content, option)
                        # 生物制品：审评任务分类选项数
                        yield from _iter_review_task_queries(
                            content,
                            page,
                            option,
                            task_options,
                            current_drug_label=drug_opt["text"],
                            logger=logger,
                            timeout_ms=timeout_ms,
                        )
                    # 已在上支处理本公示类型，勿再执行下方化药/中药通用逻辑
                    continue
                # 非化药-ANDA：审评任务分类选项数
                task_options = get_review_task_type_options(content, option)
                # 非化药-ANDA：审评任务分类选项数
                yield from _iter_review_task_queries(
                    content,
                    page,
                    option,
                    task_options,
                    current_drug_label=None,
                    logger=logger,
                    timeout_ms=timeout_ms,
                )
        finally:
            context.close()
            browser.close()
