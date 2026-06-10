"""申办方中文匹配辅助：NMPA 浏览器查询 + DB 回写.

- ``NmpaDatasearchBrowser``：Playwright 打开 NMPA，搜索 clean_name，匹配最短 f0，保存详情 HTML
- ``open_nmpa_datasearch_session`` / ``close_nmpa_datasearch_session``：基于 ``common.browser_sync`` 的会话开关
- 详情文件命名：``{clean_name}-{匹配企业名称}.html``
- ``apply_nmpa_company_match_result``：将匹配结果回写 ``trials_company``
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from playwright.sync_api import BrowserContext, Page, Playwright, TimeoutError as PlaywrightTimeoutError

from common.browser import BrowserConfig
from common.browser_sync import close_browser, create_browser, create_browser_context, create_browser_page
from database.repositories.trials_company import TrialCompanyRepository

# region NMPA 页面常量与选择器
NMPA_TARGET_URL = "https://www.nmpa.gov.cn/datasearch/home-index.html#category=yp"
NMPA_RESULT_SEARCH_INPUT_SELECTOR = "#home > div.container > div:nth-child(1) > div.search-input.myselselect > div.sousuo.putongsousuo > div > input"
NMPA_RESULT_SEARCH_BUTTON_SELECTOR = "#home > div.container > div:nth-child(1) > div.search-input.myselselect > div.sousuo.putongsousuo > div > div > button"
NMPA_COUNT_NUMS_API_PATTERN = "**/datasearch/data/nmpadata/countNums**"
NMPA_SEARCH_API_PATTERN = "**/datasearch/data/nmpadata/search?*"
NMPA_CONFIG_API_GLOB = "**/datasearch/config/*.json"
NMPA_RESULT_TABLE_BODY_SELECTOR = ".table-box .el-table__body tbody tr.el-table__row"
NMPA_DETAIL_PAGE_INDEX = 2
# endregion

# region cn_match 候选 clean_name 阈值
_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")

MIN_CLEAN_NAME_CJK_CHARS = 4
# endregion


def count_cjk_chars(text: str | None) -> int:
    """统计文本中 CJK 统一汉字（\\u4e00-\\u9fff）个数。

    Args:
        text: 待统计文本；为 None 时按空字符串处理

    Returns:
        汉字个数
    """
    s = text or ""
    return len(_CJK_CHAR_RE.findall(s))


def clean_name_meets_cn_match_threshold(
    clean_name: str,
    *,
    min_cjk: int = MIN_CLEAN_NAME_CJK_CHARS,
) -> bool:
    """判断 clean_name 是否达到 cn_match 最低汉字数要求。

    Args:
        clean_name: 清洗后企业名
        min_cjk: 最少汉字个数，默认 4

    Returns:
        汉字数不少于 ``min_cjk`` 时返回 True
    """
    return count_cjk_chars(clean_name) >= min_cjk


@dataclass
class NmpaSearchOutcome:
    """单次 NMPA 关键词搜索结果.

    Attributes:
        keyword: 搜索关键词（通常为 clean_name）
        status: ``ok`` / ``no_data`` / ``failed`` / ``detail_failed``
        matched_f0: 匹配到的企业名称（f0 最短）
        save_path: 详情 HTML 保存路径
        message: 补充说明或错误信息
    """

    keyword: str
    status: str
    matched_f0: str | None = None
    save_path: Path | None = None
    message: str = ""


def open_nmpa_datasearch_session(
    playwright: Playwright,
    browser_config: BrowserConfig,
    bootstrap_keyword: str,
    *,
    logger: logging.Logger | None = None,
) -> tuple[Any, Any, NmpaDatasearchBrowser]:
    """使用 ``common.browser_sync`` 创建浏览器并进入 NMPA 结果列表页.

    Args:
        playwright: sync_playwright 实例
        browser_config: 浏览器配置（含 page_timeout）
        bootstrap_keyword: 引导搜索词，用于打开结果列表标签页
        logger: 可选日志实例

    Returns:
        (browser, context, session) 三元组
    """
    # region 1. 公共 browser_sync 创建浏览器三件套
    browser = create_browser(playwright, browser_config)
    context = create_browser_context(browser, browser_config)
    page = create_browser_page(context)
    # endregion

    # region 2. NMPA 引导流程进入结果列表页
    session = NmpaDatasearchBrowser(context, page, browser_config, logger=logger)
    session.prepare_list_page(bootstrap_keyword)
    return browser, context, session
    # endregion


def close_nmpa_datasearch_session(browser: Any, context: Any) -> None:
    """关闭 NMPA 浏览器会话（委托 ``common.browser_sync.close_browser``）."""
    close_browser(browser, context)


def apply_nmpa_company_match_result(
    repo: TrialCompanyRepository,
    *,
    record_id: int,
    matched_f0: str | None = None,
) -> bool:
    """完成一次 cn_match 并回写 trials_company.

    无论是否匹配到 f0，均将 ``match_status`` 置 1；匹配成功时同时回写 ``clean_name``。

    Args:
        repo: 标准企业仓储
        record_id: 待更新记录 id
        matched_f0: NMPA 搜索结果中最短 f0；无匹配时传 None

    Returns:
        回写成功返回 True
    """
    # region 1. 完成一次 cn_match 尝试
    result = repo.finish_cn_match_attempt(record_id, matched_f0=matched_f0)
    return result


def _is_nmpa_config_json_url(url: str) -> bool:
    """匹配 datasearch/config/{随机id}.json 配置接口 URL.

    Args:
        url: 响应 URL

    Returns:
        是否为 NMPA config JSON 接口
    """
    path = url.split("?", 1)[0]
    return "datasearch/config/" in path and path.endswith(".json")


def _is_nmpa_count_nums_url(url: str) -> bool:
    """匹配 datasearch/data/nmpadata/countNums 统计接口 URL.

    Args:
        url: 响应 URL

    Returns:
        是否为 countNums 接口
    """
    return "datasearch/data/nmpadata/countNums" in url.split("?", 1)[0]


def sanitize_nmpa_download_filename(name: str) -> str:
    """将企业名称转为可用于文件名的字符串.

    Args:
        name: 原始企业名称

    Returns:
        去除 Windows 非法字符后的文件名（不含扩展名）
    """
    sanitized = re.sub(r'[\\/:*?"<>|]', "_", name.strip())
    return sanitized or "unknown"


def build_nmpa_detail_filename(keyword: str, matched_name: str) -> str:
    """构建详情 HTML 文件名：``{clean_name}-{匹配企业名称}.html``.

    Args:
        keyword: 搜索关键词（通常为 clean_name）
        matched_name: NMPA 匹配到的企业名称（f0）

    Returns:
        文件名（含 ``.html`` 扩展名）
    """
    # region 1. 分别清洗关键词与匹配名
    left = sanitize_nmpa_download_filename(keyword)
    right = sanitize_nmpa_download_filename(matched_name)
    # endregion

    # region 2. 拼接文件名
    result = f"{left}-{right}.html"
    return result


def extract_nmpa_search_list(search_data: Any) -> list[dict[str, Any]]:
    """从 NMPA search 接口响应中提取 list/records 列表.

    Args:
        search_data: nmpadata/search 接口 JSON

    Returns:
        搜索结果记录列表；无法解析时返回空列表
    """
    # region 1. 校验顶层 data 结构
    if not isinstance(search_data, dict):
        return []

    inner = search_data.get("data")
    if not isinstance(inner, dict):
        return []
    # endregion

    # region 2. 提取 list/records/rows 并过滤 dict 项
    records = inner.get("list") or inner.get("records") or inner.get("rows") or []
    if not isinstance(records, list):
        return []

    result = [item for item in records if isinstance(item, dict)]
    return result


def pick_shortest_nmpa_f0(records: list[dict[str, Any]]) -> str | None:
    """多条 NMPA 结果时取 f0 字段长度最短的值.

    Args:
        records: search 接口返回的记录列表

    Returns:
        最短的 f0 文本；无有效 f0 时返回 None
    """
    # region 1. 收集有效 f0 候选
    candidates: list[tuple[int, str]] = []
    for record in records:
        f0 = record.get("f0")
        if not isinstance(f0, str) or not f0.strip():
            continue
        candidates.append((len(f0), f0.strip()))

    if not candidates:
        return None
    # endregion

    # region 2. 按长度排序取最短
    candidates.sort(key=lambda item: item[0])
    result = candidates[0][1]
    return result


class NmpaDatasearchBrowser:
    """NMPA 药品生产企业查询浏览器会话.

    在单个 BrowserContext 内顺序执行：打开首页 → 进入生产企业 → 打开结果列表页 → 逐条搜索保存详情。
    每个 Worker 线程应创建独立实例，不可跨线程共享。
    """

    def __init__(
        self,
        context: BrowserContext,
        page: Page,
        browser_config: BrowserConfig,
        *,
        logger: logging.Logger | None = None,
    ) -> None:
        """初始化 NMPA 浏览器会话.

        Args:
            context: Playwright 浏览器上下文
            page: 初始标签页（通常为第 1 个标签）
            browser_config: 浏览器配置（含 page_timeout）
            logger: 可选日志实例
        """
        self.context = context
        self.page = page
        self.browser_config = browser_config
        self.logger = logger
        self._wait_ms = browser_config.page_timeout

    def _log(self, message: str, *args: Any) -> None:
        """写入 info 日志（logger 为空时跳过）."""
        if self.logger:
            self.logger.info(message, *args)

    def prepare_list_page(self, bootstrap_keyword: str) -> Page:
        """打开 NMPA 页面并进入结果列表页（第 2 个标签页）.

        步骤: 打开首页 → 关 intro → 点「药品生产企业」→ 首页搜索 bootstrap_keyword
        → 等待结果标签页 → 关 intro → 清空结果页搜索框。

        Args:
            bootstrap_keyword: 首次搜索关键词，用于打开结果列表标签页

        Returns:
            结果列表页 Page

        Raises:
            RuntimeError: 点击「药品生产企业」后未捕获 config HTTP 200
        """
        # region 1. 打开首页并进入生产企业
        self._open_target_page()
        self._dismiss_introjs_overlay_if_present()
        self._click_drug_manufacturer_link()
        # endregion

        # region 2. 首页引导搜索，打开结果列表标签页
        self._fill_company_search_input(bootstrap_keyword)
        self._click_search_input_button()
        list_page = self._wait_all_tabs_loaded_and_switch_to_last()
        # endregion

        # region 3. 关闭引导遮罩并清空结果页搜索框
        self._dismiss_introjs_overlay_if_present(list_page)
        self._clear_result_search_input(list_page)
        self.page = list_page
        return list_page

    def search_and_save_detail(self, keyword: str, save_dir: Path) -> NmpaSearchOutcome:
        """在结果列表页搜索关键词，匹配 f0 并保存详情 HTML.

        Args:
            keyword: 搜索关键词（通常为 clean_name）
            save_dir: 详情 HTML 保存目录

        Returns:
            单次搜索 outcome（status 区分成功/无数据/失败/详情失败）
        """
        wait_ms = self._wait_ms

        # region 0. 填入关键词并定位搜索按钮
        search_input = self.page.locator(NMPA_RESULT_SEARCH_INPUT_SELECTOR)
        search_button = self.page.locator(NMPA_RESULT_SEARCH_BUTTON_SELECTOR)
        search_input.wait_for(state="visible", timeout=wait_ms)
        search_input.fill(keyword, timeout=wait_ms)
        search_button.wait_for(state="visible", timeout=wait_ms)
        # endregion

        # region 1. 点击搜索并等待 nmpadata/search 响应
        try:
            with self.page.expect_response(NMPA_SEARCH_API_PATTERN, timeout=wait_ms) as response_info:
                search_button.click(timeout=wait_ms)
            response = response_info.value
            if response.status != 200:
                return NmpaSearchOutcome(keyword, "failed", message="请求失败")

            try:
                search_data = response.json()
            except Exception:
                return NmpaSearchOutcome(keyword, "failed", message="响应解析失败")
        except PlaywrightTimeoutError:
            return NmpaSearchOutcome(keyword, "failed", message="搜索接口超时")
        # endregion

        # region 2. 解析 list，取 f0 最短的一条
        records = extract_nmpa_search_list(search_data)
        if not records:
            return NmpaSearchOutcome(keyword, "no_data", message="无数据")

        matched_f0 = pick_shortest_nmpa_f0(records)
        if matched_f0 is None:
            return NmpaSearchOutcome(keyword, "no_data", message="无有效 f0")
        # endregion

        # region 3. 点击详情，保存第 3 个标签页 HTML 后关闭详情页
        try:
            save_path = self._download_matched_detail_page(keyword, matched_f0, save_dir)
        except (PlaywrightTimeoutError, RuntimeError) as exc:
            return NmpaSearchOutcome(
                keyword,
                "detail_failed",
                matched_f0=matched_f0,
                message=str(exc),
            )
        # endregion

        # region 4. 返回成功 outcome
        result = NmpaSearchOutcome(
            keyword,
            "ok",
            matched_f0=matched_f0,
            save_path=save_path,
            message=save_path.name,
        )
        return result

    def search_only(self, keyword: str) -> NmpaSearchOutcome:
        """在结果列表页搜索关键词，仅返回匹配到的 f0，不打开详情页.

        Args:
            keyword: 搜索关键词（通常为 clean_name）

        Returns:
            单次搜索 outcome；成功时 ``status=ok`` 且 ``matched_f0`` 有值。
        """
        search_data = self._search_keyword(keyword)
        if search_data is None:
            return NmpaSearchOutcome(keyword, "failed", message="搜索接口失败")
        records = extract_nmpa_search_list(search_data)
        if not records:
            return NmpaSearchOutcome(keyword, "no_data", message="无数据")
        matched_f0 = pick_shortest_nmpa_f0(records)
        if matched_f0 is None:
            return NmpaSearchOutcome(keyword, "no_data", message="无有效 f0")
        return NmpaSearchOutcome(keyword, "ok", matched_f0=matched_f0, message="search_only")

    def _search_keyword(self, keyword: str) -> Any | None:
        """执行一次结果页搜索并返回接口 JSON，失败时返回 None."""
        wait_ms = self._wait_ms
        search_input = self.page.locator(NMPA_RESULT_SEARCH_INPUT_SELECTOR)
        search_button = self.page.locator(NMPA_RESULT_SEARCH_BUTTON_SELECTOR)
        search_input.wait_for(state="visible", timeout=wait_ms)
        search_input.fill(keyword, timeout=wait_ms)
        search_button.wait_for(state="visible", timeout=wait_ms)

        try:
            with self.page.expect_response(NMPA_SEARCH_API_PATTERN, timeout=wait_ms) as response_info:
                search_button.click(timeout=wait_ms)
            response = response_info.value
            if response.status != 200:
                return None
            return response.json()
        except Exception:
            return None

    def _open_target_page(self) -> None:
        """导航到 NMPA 首页并等待 config 接口与页面加载."""
        self._log("  正在打开: {}", NMPA_TARGET_URL)

        # region 1. goto 并等待 config 响应
        try:
            with self.page.expect_response(
                lambda r: _is_nmpa_config_json_url(r.url),
                timeout=self.browser_config.page_timeout,
            ) as response_info:
                self.page.goto(NMPA_TARGET_URL, timeout=self.browser_config.page_timeout)
            response = response_info.value
            self._log("  打开页面时已收到 config 响应, HTTP 状态: {}", response.status)
        except PlaywrightTimeoutError:
            self._log("  打开页面时未同步捕获 config 响应")
        # endregion

        # region 2. 等待页面完全加载
        self._wait_page_fully_loaded(self.page)
        # endregion

    def _wait_page_fully_loaded(self, page: Page) -> None:
        """等待页面 domcontentloaded / load / networkidle."""
        # region 1. 依次等待三种 load_state
        page.wait_for_load_state("domcontentloaded", timeout=self._wait_ms)
        page.wait_for_load_state("load", timeout=self._wait_ms)
        page.wait_for_load_state("networkidle", timeout=self._wait_ms)
        # endregion

    def _dismiss_introjs_overlay_if_present(self, page: Page | None = None, *, wait_ms: int = 5000) -> None:
        """关闭 intro.js 新手引导遮罩（存在则点击）."""
        # region 1. 检测遮罩并点击关闭
        target = page or self.page
        overlay = target.locator(".introjs-overlay")
        try:
            overlay.first.wait_for(state="visible", timeout=wait_ms)
        except PlaywrightTimeoutError:
            return
        overlay.first.click(timeout=5000)
        # endregion

    def _click_drug_manufacturer_link(self) -> None:
        """点击「药品生产企业」并等待 config 接口 HTTP 200."""
        # region 1. 定位链接并点击，等待 config HTTP 200
        link = self.page.locator('a[title="药品生产企业"]')
        link.first.wait_for(state="visible", timeout=self._wait_ms)
        try:
            with self.page.expect_response(
                lambda r: _is_nmpa_config_json_url(r.url) and r.status == 200,
                timeout=self._wait_ms,
            ) as response_info:
                link.first.click(timeout=self._wait_ms)
            response = response_info.value
            self._log("  已收到 config 响应, HTTP 状态: {}", response.status)
        except PlaywrightTimeoutError as exc:
            raise RuntimeError("点击药品生产企业后未捕获 config 响应 HTTP 200") from exc
        # endregion

    def _fill_company_search_input(self, keyword: str) -> None:
        """在首页 search-input 区域填入引导搜索词."""
        search_input = self.page.locator('div[class*="search-input"] input').first
        search_input.wait_for(state="visible", timeout=self._wait_ms)
        search_input.fill(keyword, timeout=self._wait_ms)

    def _click_search_input_button(self) -> None:
        """点击首页搜索按钮并等待 countNums HTTP 200（超时仅记日志）."""
        # region 1. 点击搜索并等待 countNums 响应
        search_box = self.page.locator('div[class*="search-input"]').first
        button = search_box.locator("button").first
        button.wait_for(state="visible", timeout=self._wait_ms)
        try:
            with self.page.expect_response(
                lambda r: _is_nmpa_count_nums_url(r.url) and r.status == 200,
                timeout=self._wait_ms,
            ) as response_info:
                button.click(timeout=self._wait_ms)
            response = response_info.value
            self._log("  已收到 countNums 响应, HTTP 状态: {}", response.status)
        except PlaywrightTimeoutError:
            self._log("  点击搜索后未同步捕获 countNums 响应 HTTP 200")
        # endregion

    def _wait_all_tabs_loaded(self, *, settle_ms: int = 1000) -> None:
        """等待上下文内所有标签页加载完成."""
        if not self.context.pages:
            return

        # region 1. 短暂 settle 后逐标签页等待 load_state
        self.context.pages[0].wait_for_timeout(settle_ms)
        for idx, tab in enumerate(self.context.pages, start=1):
            tab.wait_for_load_state("domcontentloaded", timeout=self._wait_ms)
            tab.wait_for_load_state("load", timeout=self._wait_ms)
            try:
                tab.wait_for_load_state("networkidle", timeout=self._wait_ms)
            except PlaywrightTimeoutError:
                self._log("    标签页 {} networkidle 超时 (可忽略)", idx)
        # endregion

    def _wait_all_tabs_loaded_and_switch_to_last(self) -> Page:
        """等待所有标签页加载并切换到最后一个（结果列表页）."""
        if not self.context.pages:
            raise RuntimeError("浏览器上下文内无标签页")

        # region 1. 等待全部标签页加载
        self._log("  当前标签页数量: {}", len(self.context.pages))
        self._wait_all_tabs_loaded()
        # endregion

        # region 2. 切换到最后一个标签页
        last_page = self.context.pages[-1]
        last_page.bring_to_front()
        return last_page

    def _clear_result_search_input(self, page: Page) -> None:
        """清空结果页普通搜索输入框."""
        search_input = page.locator(NMPA_RESULT_SEARCH_INPUT_SELECTOR)
        search_input.wait_for(state="visible", timeout=self._wait_ms)
        search_input.fill("", timeout=self._wait_ms)

    def _click_detail_button_for_company(self, page: Page, company_name: str) -> None:
        """在结果表格中按企业名称精确匹配行并点击「详情」.

        Args:
            page: 结果列表页
            company_name: 表格「企业名称」列文本（通常为 matched f0）

        Raises:
            RuntimeError: 表格中未找到对应行
        """
        # region 1. 遍历表格行，按企业名称精确匹配并点击详情
        rows = page.locator(NMPA_RESULT_TABLE_BODY_SELECTOR)
        rows.first.wait_for(state="visible", timeout=self._wait_ms)
        for index in range(rows.count()):
            row = rows.nth(index)
            name = row.locator("td").nth(1).inner_text(timeout=self._wait_ms).strip()
            if name != company_name:
                continue
            row.locator('button:has-text("详情")').click(timeout=self._wait_ms)
            return
        # endregion

        raise RuntimeError(f"未在表格中找到企业: {company_name}")

    def _download_matched_detail_page(
        self,
        keyword: str,
        matched_name: str,
        save_dir: Path,
    ) -> Path:
        """点击详情、保存第 3 个标签页 HTML，关闭详情页并回到列表页.

        Args:
            keyword: 搜索关键词（通常为 clean_name）
            matched_name: 匹配到的企业名称（f0）
            save_dir: HTML 保存目录

        Returns:
            写入的 HTML 文件路径

        Raises:
            RuntimeError: 详情页未打开
        """
        # region 1. 点击详情并等待新标签页
        with self.context.expect_page(timeout=self._wait_ms) as page_info:
            self._click_detail_button_for_company(self.page, matched_name)
        detail_page = page_info.value
        detail_page.wait_for_load_state("load", timeout=self._wait_ms)
        self._wait_all_tabs_loaded()
        # endregion

        # region 2. 校验详情页标签数并写入 HTML
        if len(self.context.pages) <= NMPA_DETAIL_PAGE_INDEX:
            raise RuntimeError(f"详情页未打开，当前标签页数: {len(self.context.pages)}")

        detail_html_page = self.context.pages[NMPA_DETAIL_PAGE_INDEX]
        save_dir.mkdir(parents=True, exist_ok=True)
        save_path = save_dir / build_nmpa_detail_filename(keyword, matched_name)
        save_path.write_text(detail_html_page.content(), encoding="utf-8")
        # endregion

        # region 3. 关闭详情页并回到列表页
        self.context.pages[-1].close()
        self.page.bring_to_front()
        return save_path
