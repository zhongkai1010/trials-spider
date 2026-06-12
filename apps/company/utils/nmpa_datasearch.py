"""NMPA 药品数据查询：浏览器会话、批量匹配与 DB 回写.

浏览器交互与 ``tests/company/test_company_browser.py`` 一致：坐标点击、键盘输入、监听接口响应。

对外入口（文件末尾）:
    - ``process_nmpa_company_match_rows``：Worker 多线程批量匹配
    - ``open_nmpa_datasearch_session`` / ``close_nmpa_datasearch_session``：浏览器会话开关
    - ``apply_nmpa_company_match_result``：单条 DB 回写

详情文件命名：``{clean_name}.html``
"""

from __future__ import annotations

import logging
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Literal

from playwright.sync_api import (
    BrowserContext,
    Error as PlaywrightError,
    Page,
    Playwright,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)

from common.address import RegionJson, find_best_match
from common.address_region import parse_address_with_region_json
from common.browser import BrowserConfig
from common.browser_sync import close_browser, create_browser, create_browser_context, create_browser_page
from database import session_scope
from database.repositories.trials_company import TrialCompanyRepository
from database.types import DatabaseConfig

# region 页面常量（坐标与 test_company_browser.py 一致）
NMPA_TARGET_URL = "https://www.nmpa.gov.cn/datasearch/home-index.html#category=yp"
NMPA_SEARCH_API_PATTERN = "**/datasearch/data/nmpadata/search?*"
NMPA_COUNT_NUMS_API_PATTERN = "**/datasearch/data/nmpadata/countNums**"

NMPA_HOME_SEARCH_INPUT_XY = (782, 358)
NMPA_HOME_SEARCH_BUTTON_XY = (1297, 364)
NMPA_DRUG_MANUFACTURER_XY = (862, 509)
NMPA_RESULT_SEARCH_INPUT_XY = (937, 166)
NMPA_RESULT_SEARCH_BUTTON_XY = (1208, 168)
NMPA_RESULT_DETAIL_XY = (1508, 336)

MAX_BROWSER_RESTARTS = 5
_TAB_SETTLE_MS = 1000
_OVERLAY_DISMISS_SLEEP_S = 2
# endregion

_MatchRowOutcome = Literal["inserted", "skipped", "error"]

_NMPA_DETAIL_FIELD_MAP = {
    "企业名称": "clean_name",
    "许可证编号": "license_number",
    "省份": "province",
    "统一社会信用代码": "unified_social_credit_code",
    "分类码": "classification_code",
    "住所（经营场所）": "address",
    "法定代表人": "legal_representative",
    "企业负责人": "enterprise_principal",
    "质量负责人": "quality_principal",
    "生产负责人": "production_principal",
    "质量受权人": "quality_authorized_person",
    "生产地址和生产范围": "production_scope",
    "发证机关": "issuing_authority",
    "有效期至": "valid_until",
    "发证日期": "issue_date",
    "备注": "remarks",
    "许可证状态": "license_status",
}


@dataclass
class _NmpaBatchRuntime:
    """单个线程批量匹配的运行状态.

    row_index 指向当前正在处理的记录；浏览器异常时不会前进，重启后继续处理同一条。
    restart_count 只统计当前记录的连续浏览器重启次数，成功或跳过当前记录后会清零。
    """

    stats: dict[str, int] = field(default_factory=lambda: {"inserted": 0, "skipped": 0, "error": 0})
    row_index: int = 0
    restart_count: int = 0
    pbar: Any = None
    pbar_lock: threading.Lock | None = None


class NmpaBrowserStepError(RuntimeError):
    """NMPA 页面步骤失败，需要关闭浏览器并从当前记录重新开始.

    页面自动化使用固定坐标和接口监听，任何关键步骤超时都容易导致后续页面状态不可控。
    抛出这个异常后，上层批量处理会统一关闭当前浏览器会话，再重新进入 NMPA 列表页重试当前记录。
    """

    def __init__(self, step_name: str, message: str) -> None:
        self.step_name = step_name
        super().__init__(f"{step_name}: {message}")


@dataclass
class NmpaSearchOutcome:
    """单次 NMPA 关键词搜索结果.

    Attributes:
        keyword: 搜索关键词（通常为 clean_name）
        status: ``ok`` / ``no_data`` / ``failed`` / ``detail_failed``
        matched_f0: 匹配到的企业名称（f0 最短）
        save_path: 详情 HTML 保存路径
        detail_fields: 从详情 HTML 解析出的企业许可证字段
        message: 补充说明或错误信息
    """

    keyword: str
    status: str
    matched_f0: str | None = None
    save_path: Path | None = None
    detail_fields: dict[str, str] = field(default_factory=dict)
    message: str = ""


class _NmpaDetailTableParser(HTMLParser):
    """从 NMPA 详情页两列表格中提取文本单元格.

    NMPA 页面由 Vue/Element UI 渲染，保存后的 HTML 里真实值在 ``table`` 的 ``td`` 中。
    这里不依赖第三方 HTML 库，只收集 ``td`` 文本，再按「字段名、字段值」成对解析。
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._in_td = False
        self._current_parts: list[str] = []
        self.cells: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """进入 td 时开始收集文本；其他标签只作为文本容器忽略."""
        if tag.lower() == "td":
            # 仅解析表格单元格，忽略表头与其它装饰节点
            self._in_td = True
            self._current_parts = []

    def handle_data(self, data: str) -> None:
        """收集 td 内所有文本片段，保留后续合并所需内容."""
        if self._in_td:
            self._current_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        """离开 td 时压缩空白并保存一个单元格文本."""
        if tag.lower() != "td" or not self._in_td:
            return
        self._in_td = False
        # 同一 td 内多段文本合并后再规范化，避免换行导致字段值断裂
        text = _normalize_nmpa_detail_text("".join(self._current_parts))
        self.cells.append(text)
        self._current_parts = []


# region 底层工具：URL 判定、日志、响应解析、文件名


def _is_nmpa_config_json_url(url: str) -> bool:
    """匹配 datasearch/config/{随机id}.json 配置接口 URL."""
    path = url.split("?", 1)[0]
    return "datasearch/config/" in path and path.endswith(".json")


def _is_nmpa_count_nums_url(url: str) -> bool:
    """匹配 datasearch/data/nmpadata/countNums 统计接口 URL."""
    return "datasearch/data/nmpadata/countNums" in url.split("?", 1)[0]


def _log_info(logger: logging.Logger | None, message: str, *args: Any) -> None:
    """写入 info 日志；logger 为空时跳过."""
    if logger:
        logger.info(message, *args)


def _raise_step_timeout(step_name: str, exc: PlaywrightTimeoutError) -> None:
    """将 Playwright 超时统一转为业务异常，交给批量层重启浏览器."""
    raise NmpaBrowserStepError(step_name, f"页面步骤超时: {exc}") from exc


def _raise_step_error(step_name: str, exc: Exception) -> None:
    """将浏览器状态异常统一转为业务异常，避免后续步骤在脏页面上继续执行."""
    raise NmpaBrowserStepError(step_name, str(exc)) from exc


def sanitize_nmpa_download_filename(name: str) -> str:
    """将企业名称转为可用于文件名的字符串（去除 Windows 非法字符）."""
    # Windows 文件名禁止字符统一替换为下划线
    sanitized = re.sub(r'[\\/:*?"<>|]', "_", name.strip())
    return sanitized or "unknown"


def build_nmpa_detail_filename(keyword: str, matched_name: str) -> str:
    """构建详情 HTML 文件名：``{clean_name}.html``.

    matched_name 保留在函数签名中，兼容既有调用；当前命名只使用搜索前的 clean_name。
    """
    left = sanitize_nmpa_download_filename(keyword)
    return f"{left}.html"


def build_nmpa_detail_path(save_dir: Path, clean_name: str) -> Path:
    """根据 clean_name 构建本地详情 HTML 路径.

    Args:
        save_dir: 详情 HTML 保存目录。
        clean_name: 当前 ``trials_company.clean_name``，也是详情文件名来源。

    Returns:
        ``save_dir / {clean_name}.html``。这里不要求文件一定存在。
    """
    return save_dir / build_nmpa_detail_filename(clean_name, "")


def _normalize_nmpa_detail_text(text: str) -> str:
    """清洗详情页单元格文本：反转义、去首尾空白、压缩横向空白."""
    value = unescape(text or "").replace("\xa0", " ")
    # 横向空白压成单空格，保留换行供「生产地址和生产范围」等多行字段
    value = re.sub(r"[ \t\r\f\v]+", " ", value)
    value = re.sub(r" *\n+ *", "\n", value)
    return value.strip()


def _normalize_nmpa_detail_label(text: str) -> str:
    """标准化详情页字段名，兼容「分类码  」等多余空白."""
    value = _normalize_nmpa_detail_text(text)
    value = re.sub(r"\s+", "", value)
    return value.strip()


def _fill_region_fields_from_address(fields: dict[str, str], region_data: RegionJson | None) -> None:
    """根据住所地址补全 city/district.

    NMPA 详情页给的是「省份」和「住所（经营场所）」；这里将省份作为提示拼到地址前，
    再交给 ``common.address_region.parse_address_with_region_json`` 推算市、区。
    """
    if region_data is None:
        return

    address = str(fields.get("address") or "").strip()
    if not address:
        return

    province_hint = str(fields.get("province") or "").strip()
    text = f"{province_hint}{address}"
    province, city, district = parse_address_with_region_json(text, region_data)
    if not (city and district):
        fallback_province, fallback_city, fallback_district = _parse_region_by_best_match(
            text,
            region_data,
            province_hint=province_hint,
        )
        province = province or fallback_province
        city = city or fallback_city
        district = district or fallback_district
    if province and not province_hint:
        fields["province"] = province
    fields["city"] = city or ""
    fields["district"] = district or ""


def _parse_region_by_best_match(
    text: str,
    region_data: RegionJson,
    *,
    province_hint: str = "",
) -> tuple[str | None, str | None, str | None]:
    """使用 address.json 最长匹配兜底解析省市区.

    ``parse_address_with_region_json`` 会做严格一致性校验；药企地址里有时只出现县级市，
    如“四会市”，严格解析可能只返回省。这里兜底按 district/city/province 索引最长命中，
    再从 full_path 解码出上级市和区县。
    """
    idx = region_data.indexes
    for level, mapping in (
        ("district", idx.district_names),
        ("city", idx.city_names),
        ("province", idx.province_names),
    ):
        for code in _iter_region_codes_by_match_length(text, mapping, region_data=region_data, level=level):
            full_path = idx.full_path_by_code.get(code, "")
            if province_hint and province_hint not in full_path:
                continue
            names = _decode_region_full_path(full_path, level=level)
            if any(names):
                return names
    return None, None, None


def _iter_region_codes_by_match_length(
    text: str,
    mapping: dict[str, str],
    *,
    region_data: RegionJson,
    level: str,
) -> list[str]:
    """按命中名称长度降序返回候选 code，供省份约束后继续尝试次优候选."""
    candidates: list[tuple[int, str]] = []
    seen: set[str] = set()
    for name, code in mapping.items():
        if not name or not code or code in seen:
            continue
        if name in text:
            if level == "district" and not _is_valid_district_match(text, name, code, region_data):
                continue
            candidates.append((len(name), code))
            seen.add(code)
    candidates.sort(key=lambda item: (-item[0], item[1]))
    return [code for _, code in candidates]


def _is_valid_district_match(text: str, matched_name: str, code: str, region_data: RegionJson) -> bool:
    """校验区县命中，避免把道路名中的短别名误判为区县.

    例如“苏州工业园区长阳街”中的“长阳”只是道路名片段，不应命中
    “长阳土家族自治县”。完整区县名或带区/县/市等行政后缀的名称仍保留。
    """
    full_path = region_data.indexes.full_path_by_code.get(code, "")
    district_name = full_path.split("/")[-1] if full_path else matched_name
    if district_name and district_name in text:
        return True
    return bool(re.search(r"(区|县|市|旗|自治县|自治旗|林区|特区)$", matched_name))


def _decode_region_full_path(full_path: str, *, level: str) -> tuple[str | None, str | None, str | None]:
    """从 address.json full_path 解码 province/city/district."""
    parts = [part for part in full_path.split("/") if part]

    if level == "district" and len(parts) >= 4:
        return parts[-3], parts[-2], parts[-1]

    if level == "city" and len(parts) >= 3:
        return parts[-2], parts[-1], None

    if level == "province" and len(parts) >= 2:
        return parts[-1], None, None

    if len(parts) == 1:
        return parts[0], None, None
    return None, None, None


def parse_nmpa_detail_html(html: str, region_data: RegionJson | None = None) -> dict[str, str]:
    """解析 NMPA 药品生产企业详情 HTML，返回可回写 ``trials_company`` 的字段.

    页面主体是两列表格，左侧为中文字段名，右侧为字段值。
    遇到“注/详情”等非企业字段会自动忽略；空值字段不回写，避免覆盖已有有效数据。
    传入 region_data 时，会根据 address 推算 city/district。
    """
    parser = _NmpaDetailTableParser()
    parser.feed(html or "")
    parser.close()

    fields: dict[str, str] = {}
    cells = parser.cells
    # 两列表格按「标签、值」成对遍历；奇数个单元格时忽略最后一个孤立标签
    for idx in range(0, len(cells) - 1, 2):
        label = _normalize_nmpa_detail_label(cells[idx])
        value = _normalize_nmpa_detail_text(cells[idx + 1])
        column_name = _NMPA_DETAIL_FIELD_MAP.get(label)
        # 未映射字段（如页面脚注）与空值均跳过，避免误覆盖 DB
        if column_name and value:
            fields[column_name] = value
    if fields:
        # NMPA 药品生产企业详情页均为中国境内企业数据源
        fields["country"] = "中国"
    _fill_region_fields_from_address(fields, region_data)
    return fields


def load_existing_nmpa_detail_outcome(
    clean_name: str,
    save_dir: Path,
    *,
    region_data: RegionJson | None = None,
) -> NmpaSearchOutcome | None:
    """若本地已存在 ``{clean_name}.html``，直接解析为匹配结果.

    Args:
        clean_name: 当前 DB 记录的 clean_name。
        save_dir: 详情 HTML 保存目录。
        region_data: 地址解析 JSON；传入时会根据详情地址补全 city/district。

    Returns:
        文件不存在时返回 None；文件存在时返回 ``status="ok"`` 的
        :class:`NmpaSearchOutcome`，其中 ``matched_f0`` 取详情页解析出的企业名称，
        ``detail_fields`` 为详情字段。

    Raises:
        OSError: 文件存在但读取失败。
    """
    detail_path = build_nmpa_detail_path(save_dir, clean_name)
    if not detail_path.exists() or not detail_path.is_file():
        return None

    html = detail_path.read_text(encoding="utf-8")
    detail_fields = parse_nmpa_detail_html(html, region_data=region_data)
    matched_f0 = str(detail_fields.get("clean_name") or clean_name or "").strip()
    if matched_f0:
        detail_fields["clean_name"] = matched_f0
    return NmpaSearchOutcome(
        keyword=clean_name,
        status="ok",
        matched_f0=matched_f0,
        save_path=detail_path,
        detail_fields=detail_fields,
        message="existing_detail_file",
    )


def extract_nmpa_search_list(search_data: Any) -> list[dict[str, Any]]:
    """从 NMPA search 接口响应中提取 list/records 列表."""
    if not isinstance(search_data, dict):
        return []

    inner = search_data.get("data")
    if not isinstance(inner, dict):
        return []

    # 不同版本接口字段名可能为 list / records / rows
    records = inner.get("list") or inner.get("records") or inner.get("rows") or []
    if not isinstance(records, list):
        return []

    return [item for item in records if isinstance(item, dict)]


def parse_nmpa_search_total(search_data: dict[str, Any]) -> int:
    """从 search 接口 JSON 中解析 ``data.total``."""
    inner = search_data.get("data")
    if not isinstance(inner, dict):
        return 0
    total = inner.get("total")
    if isinstance(total, int):
        return total
    if isinstance(total, str) and total.isdigit():
        return int(total)
    return 0


def pick_shortest_nmpa_f0_record(records: list[dict[str, Any]]) -> dict[str, Any] | None:
    """多条 NMPA 结果时取 f0 字段长度最短的一条记录."""
    candidates: list[tuple[int, dict[str, Any]]] = []
    for record in records:
        f0 = record.get("f0")
        if not isinstance(f0, str) or not f0.strip():
            continue
        candidates.append((len(f0.strip()), record))

    if not candidates:
        return None

    # 最短 f0 通常最接近标准企业全称，减少误匹配长别名
    candidates.sort(key=lambda item: item[0])
    return candidates[0][1]


# endregion


# region 浏览器步骤：页面加载与引导（prepare_list_page 调用顺序）


def _wait_page_fully_loaded(
    page: Page,
    *,
    timeout_ms: int,
    step_name: str,
    logger: logging.Logger | None = None,
) -> None:
    """等待关键加载状态；DOM/load 超时视为步骤失败，networkidle 超时仅记日志."""
    try:
        # DOM 与主资源未就绪时后续坐标点击极易错位
        page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
        page.wait_for_load_state("load", timeout=timeout_ms)
    except PlaywrightTimeoutError as exc:
        _raise_step_timeout(step_name, exc)

    try:
        # NMPA 站点常有长连接，networkidle 超时仅记日志不中断流程
        page.wait_for_load_state("networkidle", timeout=timeout_ms)
    except PlaywrightTimeoutError as exc:
        _log_info(logger, "  networkidle 超时 (站点可能有长连接，继续): {}", exc)


def _run_action_expect_config(
    page: Page,
    action: Callable[[], None],
    *,
    wait_ms: int,
    action_label: str,
    logger: logging.Logger | None = None,
) -> None:
    """执行页面操作并尝试同步捕获 config 接口响应.

    config 响应偶尔无法被同步捕获，旧流程会继续执行；这里保持该行为。
    但如果 action 本身超时或 Playwright 报错，说明页面状态已经不可信，需要交给上层重启浏览器。
    """
    # 区分「点击本身超时」与「点击成功但未捕获 config」两种失败
    action_done = False

    def _safe_action() -> None:
        nonlocal action_done
        try:
            action()
            action_done = True
        except PlaywrightTimeoutError as exc:
            _raise_step_timeout(action_label, exc)
        except PlaywrightError as exc:
            _raise_step_error(action_label, exc)

    try:
        # 须在触发操作前注册监听，才能与 config 请求对齐
        with page.expect_response(
            lambda r: _is_nmpa_config_json_url(r.url),
            timeout=wait_ms,
        ) as response_info:
            _safe_action()
        response = response_info.value
        _log_info(logger, "  {} 已收到 config 响应, HTTP 状态: {}", action_label, response.status)
    except PlaywrightTimeoutError as exc:
        if not action_done:
            _raise_step_timeout(action_label, exc)
        # 操作已完成但未捕获 config 时沿用旧流程继续，不视为致命错误
        _log_info(logger, "  {} 未同步捕获 config 响应", action_label)
    except PlaywrightError as exc:
        _raise_step_error(action_label, exc)


def _open_target_page(page: Page, *, wait_ms: int, logger: logging.Logger | None = None) -> None:
    """步骤 1：打开 NMPA 首页并等待加载完成."""
    _log_info(logger, "  正在打开: {}", NMPA_TARGET_URL)

    def _goto() -> None:
        # 包成无参 callable，供 expect_response 与 goto 同步执行
        page.goto(NMPA_TARGET_URL, timeout=wait_ms)

    _run_action_expect_config(page, _goto, wait_ms=wait_ms, action_label="打开页面", logger=logger)
    _wait_page_fully_loaded(page, timeout_ms=wait_ms, step_name="打开页面后等待加载", logger=logger)


def _click_screen_lower_blank(page: Page, *, logger: logging.Logger | None = None) -> None:
    """点击屏幕偏下空白处关闭浮层."""
    viewport_size = page.viewport_size
    if viewport_size:
        # 与 test_company_browser 一致：视口水平居中、偏下 75% 处点击关浮层
        dismiss_x = viewport_size["width"] // 2
        dismiss_y = int(viewport_size["height"] * 0.75)
    else:
        dismiss_x, dismiss_y = 960, 810
    try:
        page.mouse.click(dismiss_x, dismiss_y)
    except PlaywrightError as exc:
        _raise_step_error("点击空白处关闭浮层", exc)
    _log_info(logger, "  已点击关闭浮层 ({}, {})", dismiss_x, dismiss_y)
    # 浮层关闭动画未完成时立即操作容易点到遮罩
    page.wait_for_timeout(_OVERLAY_DISMISS_SLEEP_S * 1000)


def _switch_drug_manufacturer(page: Page, *, wait_ms: int, logger: logging.Logger | None = None) -> None:
    """步骤 3：点击坐标切换「药品生产企业」."""
    click_x, click_y = NMPA_DRUG_MANUFACTURER_XY

    def _click() -> None:
        page.mouse.click(click_x, click_y)

    _run_action_expect_config(
        page,
        _click,
        wait_ms=wait_ms,
        action_label=f"点击 ({click_x}, {click_y})",
        logger=logger,
    )


def _fill_home_search_keyword(
    page: Page,
    *,
    wait_ms: int,
    keyword: str,
    logger: logging.Logger | None = None,
) -> None:
    """步骤 4：点击首页搜索框并键盘输入引导词."""
    click_x, click_y = NMPA_HOME_SEARCH_INPUT_XY
    try:
        page.mouse.move(click_x, click_y)
        page.mouse.click(click_x, click_y)
    except PlaywrightError as exc:
        _raise_step_error("点击首页搜索框", exc)
    _log_info(logger, "  已点击首页搜索输入区域 ({}, {})", click_x, click_y)
    try:
        page.keyboard.type(keyword, delay=100)
    except PlaywrightError as exc:
        _raise_step_error("输入首页引导搜索词", exc)
    _log_info(logger, "  已输入引导搜索词: {}", keyword)


def _click_home_search_button(page: Page, *, wait_ms: int, logger: logging.Logger | None = None) -> None:
    """步骤 5：点击首页搜索按钮，监听 countNums HTTP 200.

    countNums 是进入列表页前的关键响应，超时后后续标签页可能不会打开，因此抛出步骤异常触发重启。
    """
    click_x, click_y = NMPA_HOME_SEARCH_BUTTON_XY
    click_done = False

    def _click() -> None:
        nonlocal click_done
        page.mouse.move(click_x, click_y)
        page.mouse.click(click_x, click_y)
        click_done = True

    try:
        # countNums 200 是打开结果列表标签页的前置条件，超时需重启浏览器
        with page.expect_response(
            lambda r: _is_nmpa_count_nums_url(r.url) and r.status == 200,
            timeout=wait_ms,
        ) as response_info:
            _click()
        response = response_info.value
        _log_info(logger, "  已点击首页搜索按钮 ({}, {}), countNums HTTP {}", click_x, click_y, response.status)
    except PlaywrightTimeoutError as exc:
        if not click_done:
            _raise_step_timeout("点击首页搜索按钮", exc)
        _raise_step_timeout("点击首页搜索按钮并等待 countNums", exc)
    except PlaywrightError as exc:
        _raise_step_error("点击首页搜索按钮", exc)


def _switch_to_last_tab(
    context: BrowserContext,
    *,
    wait_ms: int,
    logger: logging.Logger | None = None,
) -> Page:
    """步骤 6：切换至最后一个标签页（结果列表页）."""
    if not context.pages:
        raise NmpaBrowserStepError("切换结果列表页", "浏览器上下文内无标签页")

    if len(context.pages) > 1:
        # 新标签弹出后短暂等待，避免切页时 DOM 尚未稳定
        context.pages[0].wait_for_timeout(_TAB_SETTLE_MS)

    _log_info(logger, "  当前标签页数量: {}", len(context.pages))
    for idx, tab in enumerate(context.pages, start=1):
        try:
            tab.wait_for_load_state("load", timeout=wait_ms)
        except PlaywrightTimeoutError as exc:
            _raise_step_timeout(f"等待第 {idx} 个标签页加载", exc)
        _log_info(logger, "  标签页 {}: {} | {}", idx, tab.title(), tab.url)

    # 首页搜索会在新标签打开结果列表，始终取最后一个标签页
    active_page = context.pages[-1]
    active_page.bring_to_front()
    _wait_page_fully_loaded(active_page, timeout_ms=wait_ms, step_name="等待结果列表页加载", logger=logger)
    return active_page


# endregion


# region 浏览器步骤：结果页搜索与详情（search_and_save_detail / search_only 调用顺序）


def _clear_result_search_input(page: Page, *, wait_ms: int, logger: logging.Logger | None = None) -> None:
    """步骤 8：点击搜索框，Right 移至末尾后 Backspace 清空."""
    click_x, click_y = NMPA_RESULT_SEARCH_INPUT_XY
    try:
        page.mouse.move(click_x, click_y)
        page.mouse.click(click_x, click_y)
    except PlaywrightError as exc:
        _raise_step_error("点击结果页搜索框", exc)
    _log_info(logger, "  已点击结果页搜索输入区域 ({}, {})", click_x, click_y)

    try:
        # 用 elementFromPoint 读取点击处输入框长度，兼容焦点未自动聚焦的情况
        text_info: dict[str, int | str] = page.evaluate(
            """([px, py]) => {
                const focused = document.activeElement;
                if (focused && (focused.tagName === 'INPUT' || focused.tagName === 'TEXTAREA')) {
                    const text = focused.value || '';
                    return { count: text.length, text };
                }
                const el = document.elementFromPoint(px, py);
                if (!el) return { count: 0, text: '' };
                const input = el.matches('input,textarea') ? el : el.closest('input,textarea');
                if (input) {
                    const text = input.value || '';
                    return { count: text.length, text };
                }
                const text = (el.innerText || el.textContent || '').trim();
                return { count: text.length, text };
            }""",
            [click_x, click_y],
        )
    except PlaywrightError as exc:
        _raise_step_error("读取结果页搜索框内容", exc)

    char_count = int(text_info.get("count") or 0)
    if char_count:
        try:
            # 先移到末尾再逐字删除，比 Ctrl+A 更贴近真实用户操作且兼容部分输入框
            for _ in range(char_count):
                page.keyboard.press("ArrowRight")
            for _ in range(char_count):
                page.keyboard.press("Backspace")
        except PlaywrightError as exc:
            _raise_step_error("清空结果页搜索框", exc)
        _log_info(logger, "  已清空搜索框，共 {} 个字符", char_count)


def _fill_result_search_keyword(
    page: Page,
    *,
    wait_ms: int,
    keyword: str,
    logger: logging.Logger | None = None,
) -> None:
    """步骤 9：点击搜索框后键盘输入关键词."""
    click_x, click_y = NMPA_RESULT_SEARCH_INPUT_XY
    try:
        page.mouse.move(click_x, click_y)
        page.mouse.click(click_x, click_y)
        page.keyboard.type(keyword, delay=100)
    except PlaywrightError as exc:
        _raise_step_error("输入结果页搜索关键词", exc)
    _log_info(logger, "  已键盘输入搜索关键词: {}", keyword)


def _click_result_search_button(
    page: Page,
    *,
    wait_ms: int,
    logger: logging.Logger | None = None,
) -> dict[str, Any] | None:
    """步骤 10：点击搜索按钮，监听 search 接口并返回 JSON.

    search 接口未返回通常表示页面状态或网络状态异常；抛出步骤异常后由批量层重启浏览器。
    HTTP 非 200 或 JSON 格式不符合预期则作为本次搜索失败处理。
    """
    click_x, click_y = NMPA_RESULT_SEARCH_BUTTON_XY

    def _click() -> None:
        page.mouse.move(click_x, click_y)
        page.mouse.click(click_x, click_y)

    try:
        # search 接口 JSON 是后续解析 f0 的唯一数据源
        with page.expect_response(NMPA_SEARCH_API_PATTERN, timeout=wait_ms) as response_info:
            _click()
        response = response_info.value
        _log_info(logger, "  已点击搜索按钮 ({}, {}), HTTP {}", click_x, click_y, response.status)
        if response.status != 200:
            return None
        search_data = response.json()
        if not isinstance(search_data, dict):
            return None
        return search_data
    except PlaywrightTimeoutError as exc:
        _raise_step_timeout("点击结果页搜索按钮并等待 search", exc)
    except PlaywrightError as exc:
        _raise_step_error("点击结果页搜索按钮", exc)
    except Exception:
        return None


def _click_result_detail(page: Page, *, logger: logging.Logger | None = None) -> None:
    """步骤 11a：点击详情区域打开新标签页."""
    click_x, click_y = NMPA_RESULT_DETAIL_XY
    try:
        page.mouse.move(click_x, click_y)
        page.mouse.click(click_x, click_y)
    except PlaywrightError as exc:
        _raise_step_error("点击详情区域", exc)
    _log_info(logger, "  已点击详情区域 ({}, {})", click_x, click_y)


def _save_detail_tab_and_return_list_tab(
    context: BrowserContext,
    keyword: str,
    matched_f0: str,
    save_dir: Path,
    *,
    wait_ms: int,
    region_data: RegionJson | None = None,
    logger: logging.Logger | None = None,
) -> tuple[Page, Path, dict[str, str]]:
    """步骤 11b：保存详情 HTML，立即解析字段，再回到第 2 个标签（列表页）."""
    if len(context.pages) < 2:
        raise NmpaBrowserStepError("保存详情页", "标签页数量不足，无法回到列表页")

    if len(context.pages) > 1:
        context.pages[0].wait_for_timeout(_TAB_SETTLE_MS)

    _log_info(logger, "  当前标签页数量: {}", len(context.pages))
    for idx, tab in enumerate(context.pages, start=1):
        try:
            tab.wait_for_load_state("load", timeout=wait_ms)
        except PlaywrightTimeoutError as exc:
            _raise_step_timeout(f"等待详情阶段第 {idx} 个标签页加载", exc)

    # 点击详情后新标签总在末尾
    detail_page = context.pages[-1]
    detail_page.bring_to_front()
    _wait_page_fully_loaded(detail_page, timeout_ms=wait_ms, step_name="等待详情页加载", logger=logger)

    save_dir.mkdir(parents=True, exist_ok=True)
    save_path = save_dir / build_nmpa_detail_filename(keyword, matched_f0)
    try:
        html = detail_page.content()
        save_path.write_text(html, encoding="utf-8")
    except PlaywrightError as exc:
        _raise_step_error("读取详情页 HTML", exc)
    # 落盘后立即解析，避免关闭标签后无法再次读取 DOM
    detail_fields = parse_nmpa_detail_html(html, region_data=region_data)
    _log_info(logger, "  已保存详情页: {}", save_path)
    _log_info(logger, "  已解析详情字段数: {}", len(detail_fields))

    detail_page.close()

    # 索引 1 为结果列表页（0 为首页），关闭详情后必须回到列表继续下一条
    list_page = context.pages[1]
    list_page.bring_to_front()
    return list_page, save_path, detail_fields


# endregion


# region 浏览器会话类（组合上述步骤）


class NmpaDatasearchBrowser:
    """NMPA 药品生产企业查询浏览器会话.

    交互方式与 ``test_company_browser.py`` 一致；每个 Worker 线程应创建独立实例，不可跨线程共享。
    """

    def __init__(
        self,
        context: BrowserContext,
        page: Page,
        browser_config: BrowserConfig,
        *,
        region_data: RegionJson | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.context = context
        self.page = page
        self.browser_config = browser_config
        self.region_data = region_data
        self.logger = logger
        self._wait_ms = browser_config.page_timeout

    def prepare_list_page(self, bootstrap_keyword: str) -> Page:
        """打开 NMPA 并进入结果列表页：首页引导搜索 → 切换最后标签页 → 关浮层."""
        # 引导流程与 test_company_browser 步骤 1–7 一致，bootstrap_keyword 仅用于打开列表标签页
        _open_target_page(self.page, wait_ms=self._wait_ms, logger=self.logger)
        _click_screen_lower_blank(self.page, logger=self.logger)
        _switch_drug_manufacturer(self.page, wait_ms=self._wait_ms, logger=self.logger)
        _fill_home_search_keyword(
            self.page,
            wait_ms=self._wait_ms,
            keyword=bootstrap_keyword,
            logger=self.logger,
        )
        _click_home_search_button(self.page, wait_ms=self._wait_ms, logger=self.logger)
        list_page = _switch_to_last_tab(self.context, wait_ms=self._wait_ms, logger=self.logger)
        _click_screen_lower_blank(list_page, logger=self.logger)
        self.page = list_page
        return list_page

    def search_and_save_detail(self, keyword: str, save_dir: Path) -> NmpaSearchOutcome:
        """搜索关键词，匹配最短 f0，保存详情 HTML 并回到列表页."""
        matched_f0, message = self._search_keyword(keyword)
        if matched_f0 is None:
            # 接口失败与无数据分开统计，便于 Worker 区分 error/skipped
            status = "failed" if message == "搜索接口失败" else "no_data"
            return NmpaSearchOutcome(keyword, status, message=message)

        try:
            _click_result_detail(self.page, logger=self.logger)
            self.page, save_path, detail_fields = _save_detail_tab_and_return_list_tab(
                self.context,
                keyword,
                matched_f0,
                save_dir,
                wait_ms=self._wait_ms,
                region_data=self.region_data,
                logger=self.logger,
            )
        except NmpaBrowserStepError as exc:
            # 详情页失败后当前列表页状态不可控，交给批量层关闭浏览器并重试当前记录。
            return NmpaSearchOutcome(
                keyword,
                "detail_failed",
                matched_f0=matched_f0,
                message=str(exc),
            )

        return NmpaSearchOutcome(
            keyword,
            "ok",
            matched_f0=matched_f0,
            save_path=save_path,
            detail_fields=detail_fields,
            message=save_path.name,
        )

    def search_only(self, keyword: str) -> NmpaSearchOutcome:
        """搜索关键词，仅返回匹配 f0，不打开详情页."""
        matched_f0, message = self._search_keyword(keyword)
        if matched_f0 is None:
            status = "failed" if message == "搜索接口失败" else "no_data"
            return NmpaSearchOutcome(keyword, status, message=message)
        return NmpaSearchOutcome(keyword, "ok", matched_f0=matched_f0, message="search_only")

    def _search_keyword(self, keyword: str) -> tuple[str | None, str]:
        """清空 → 输入 → 搜索 → 解析 total 与最短 f0."""
        # 每条关键词独立走步骤 8–10，避免上一条残留文本污染搜索
        _clear_result_search_input(self.page, wait_ms=self._wait_ms, logger=self.logger)
        _fill_result_search_keyword(self.page, wait_ms=self._wait_ms, keyword=keyword, logger=self.logger)
        search_data = _click_result_search_button(self.page, wait_ms=self._wait_ms, logger=self.logger)
        if search_data is None:
            return None, "搜索接口失败"

        # 以接口 total 为准判空，避免 list 为空但 total 异常时的边界情况
        total = parse_nmpa_search_total(search_data)
        if total <= 0:
            return None, "无数据"

        records = extract_nmpa_search_list(search_data)
        matched = pick_shortest_nmpa_f0_record(records)
        if matched is None:
            return None, "无有效 f0"

        f0 = str(matched.get("f0") or "").strip()
        return f0, "ok"


# endregion


# region 批量匹配内部：单条 DB 回写


def _finish_nmpa_match_row(
    cfg: DatabaseConfig,
    *,
    record_id: int,
    clean_name: str,
    matched_f0: str | None,
    detail_fields: dict[str, str] | None = None,
    logger: logging.Logger,
) -> _MatchRowOutcome:
    """完成一条 NMPA 匹配尝试：``match_status`` 置 1，并回写匹配名和详情字段."""
    try:
        # 每条记录只尝试一次：无论成败都置 match_status=1
        with session_scope(cfg) as db_session:
            repo = TrialCompanyRepository(db_session)
            ok = apply_nmpa_company_match_result(
                repo,
                record_id=record_id,
                matched_f0=matched_f0,
                detail_fields=detail_fields,
            )
    except Exception as exc:
        logger.exception(
            "CN_MATCH 回写失败: id={}, clean_name={}, matched_f0={}, error={}",
            record_id,
            clean_name,
            matched_f0 or "",
            exc,
        )
        return "error"

    if not ok:
        return "error"
    matched = str(matched_f0 or "").strip()
    # 有 matched_f0 视为匹配成功（inserted），否则仅标记已尝试（skipped）
    return "inserted" if matched else "skipped"


def _add_db_result(stats: dict[str, int], db_result: _MatchRowOutcome) -> None:
    """累加单条 DB 回写结果统计."""
    stats[db_result] += 1


def _advance_pbar(runtime: _NmpaBatchRuntime) -> None:
    """每完成一条记录处理后更新进度条，并展示已匹配数."""
    pbar = runtime.pbar
    if pbar is None:
        return
    lock = runtime.pbar_lock if runtime.pbar_lock is not None else threading.Lock()
    with lock:
        pbar.update(1)
        pbar.set_postfix(已匹配=runtime.stats.get("inserted", 0))


def _close_runtime_session(browser: Any, context: Any) -> tuple[None, None, None]:
    """关闭当前浏览器会话，并返回空状态便于调用方同步清理引用."""
    close_nmpa_datasearch_session(browser, context)
    return None, None, None


def _open_runtime_session(
    playwright: Playwright,
    browser_config: BrowserConfig,
    bootstrap_keyword: str,
    logger: logging.Logger,
    region_data: RegionJson | None = None,
) -> tuple[Any, Any, NmpaDatasearchBrowser]:
    """打开浏览器并进入 NMPA 结果列表页.

    如果这里出现超时或页面状态异常，会向外抛出异常；调用方会把剩余记录计入 error。
    """
    return open_nmpa_datasearch_session(
        playwright,
        browser_config,
        bootstrap_keyword,
        region_data=region_data,
        logger=logger,
    )


def _run_nmpa_search_for_row(
    session: NmpaDatasearchBrowser,
    clean_name: str,
    save_path: Path,
    *,
    fast_match_only: bool,
) -> NmpaSearchOutcome:
    """按运行模式执行单条 NMPA 搜索.

    fast_match_only=True 时只读搜索接口结果，不打开详情页，也不会保存 HTML。
    """
    if fast_match_only:
        # 调试模式：只读 search 接口，不落详情 HTML
        return session.search_only(clean_name)
    return session.search_and_save_detail(clean_name, save_path)


def _finish_matched_row(
    cfg: DatabaseConfig,
    runtime: _NmpaBatchRuntime,
    *,
    record_id: int,
    clean_name: str,
    outcome: NmpaSearchOutcome,
    logger: logging.Logger,
    thread_id: int,
) -> None:
    """处理 NMPA 匹配成功的记录：更新进度由调用方完成，这里只做 DB 回写和日志."""
    db_result = _finish_nmpa_match_row(
        cfg,
        record_id=record_id,
        clean_name=clean_name,
        matched_f0=outcome.matched_f0,
        detail_fields=outcome.detail_fields,
        logger=logger,
    )
    _add_db_result(runtime.stats, db_result)
    if db_result == "inserted":
        logger.info(
            "  [线程{}] {}: 请求成功, {}, {}",
            thread_id,
            clean_name,
            outcome.matched_f0,
            f"已保存 {outcome.save_path.name}" if outcome.save_path else "快速匹配未保存详情",
        )
    runtime.row_index += 1
    # 当前记录已成功处理，重置连续重启计数
    runtime.restart_count = 0
    _advance_pbar(runtime)


def _finish_existing_detail_file_row(
    cfg: DatabaseConfig,
    runtime: _NmpaBatchRuntime,
    *,
    record_id: int,
    clean_name: str,
    outcome: NmpaSearchOutcome,
    logger: logging.Logger,
    thread_id: int,
) -> None:
    """处理本地已存在详情文件的记录：不走浏览器，直接解析并回写 DB."""
    db_result = _finish_nmpa_match_row(
        cfg,
        record_id=record_id,
        clean_name=clean_name,
        matched_f0=outcome.matched_f0,
        detail_fields=outcome.detail_fields,
        logger=logger,
    )
    _add_db_result(runtime.stats, db_result)
    if db_result == "inserted":
        logger.info(
            "  [线程{}] {}: 命中本地详情文件, {}, 已解析 {}",
            thread_id,
            clean_name,
            outcome.matched_f0,
            outcome.save_path.name if outcome.save_path else "",
        )
    runtime.row_index += 1
    runtime.restart_count = 0
    _advance_pbar(runtime)


def _finish_unmatched_row(
    cfg: DatabaseConfig,
    runtime: _NmpaBatchRuntime,
    *,
    record_id: int,
    clean_name: str,
    logger: logging.Logger,
    thread_id: int,
    message: str,
) -> None:
    """处理 NMPA 无数据或主动跳过的记录：match_status 置 1，但不改 clean_name."""
    db_result = _finish_nmpa_match_row(
        cfg,
        record_id=record_id,
        clean_name=clean_name,
        matched_f0=None,
        logger=logger,
    )
    _add_db_result(runtime.stats, db_result)
    logger.info("  [线程{}] {}: {}", thread_id, clean_name, message)
    runtime.row_index += 1
    # 无匹配也视为一次完整尝试，清零重启计数
    runtime.restart_count = 0
    _advance_pbar(runtime)


def _handle_unknown_outcome(
    cfg: DatabaseConfig,
    runtime: _NmpaBatchRuntime,
    *,
    record_id: int,
    clean_name: str,
    logger: logging.Logger,
    thread_id: int,
    outcome: NmpaSearchOutcome,
) -> None:
    """兜底处理未知搜索状态，避免当前记录无限循环."""
    logger.error("  [线程{}] {}: 未知结果: {}", thread_id, clean_name, outcome.status)
    # 未知 status 按 skipped 收尾，防止 while 死循环
    _finish_unmatched_row(
        cfg,
        runtime,
        record_id=record_id,
        clean_name=clean_name,
        logger=logger,
        thread_id=thread_id,
        message="未知结果，已标记为已尝试",
    )


def _mark_browser_failure_and_maybe_skip_row(
    cfg: DatabaseConfig,
    runtime: _NmpaBatchRuntime,
    *,
    rows: list[dict[str, Any]],
    clean_name: str,
    message: str,
    logger: logging.Logger,
    thread_id: int,
    max_browser_restarts: int,
) -> None:
    """记录浏览器失败；超过重启上限后跳过当前记录.

    这是“步骤超时后关闭浏览器重新开始”的核心落点：
    调用方会先关闭当前 session，再调用本函数累加重启次数。
    当重启次数未超过上限时，row_index 不变，下一轮 while 会重新打开浏览器处理同一条。
    """
    logger.warning(
        "  [线程{}] {}: {} (重启浏览器 {}/{})",
        thread_id,
        clean_name,
        message,
        runtime.restart_count + 1,
        max_browser_restarts,
    )
    runtime.restart_count += 1
    if runtime.restart_count <= max_browser_restarts:
        # 未超上限：row_index 不变，外层 while 会用新浏览器重试同一条
        return

    row = rows[runtime.row_index]
    record_id = int(row.get("id") or 0)
    _finish_unmatched_row(
        cfg,
        runtime,
        record_id=record_id,
        clean_name=clean_name,
        logger=logger,
        thread_id=thread_id,
        message="浏览器连续失败超过上限，已标记为已尝试",
    )


# endregion


# region 对外入口


def apply_nmpa_company_match_result(
    repo: TrialCompanyRepository,
    *,
    record_id: int,
    matched_f0: str | None = None,
    detail_fields: dict[str, str] | None = None,
) -> bool:
    """完成一次 cn_match 并回写 trials_company.

    无论是否匹配到 f0，均将 ``match_status`` 置 1；
    匹配成功时回写 ``name`` 与详情页解析字段，保留原 ``clean_name``。
    """
    return repo.finish_cn_match_attempt(
        record_id,
        matched_f0=matched_f0,
        detail_fields=detail_fields,
    )


def close_nmpa_datasearch_session(browser: Any, context: Any) -> None:
    """关闭 NMPA 浏览器会话（委托 ``common.browser_sync.close_browser``）."""
    close_browser(browser, context)


def open_nmpa_datasearch_session(
    playwright: Playwright,
    browser_config: BrowserConfig,
    bootstrap_keyword: str,
    *,
    region_data: RegionJson | None = None,
    logger: logging.Logger | None = None,
) -> tuple[Any, Any, NmpaDatasearchBrowser]:
    """创建浏览器并完成 NMPA 引导流程，进入结果列表页.

    Returns:
        (browser, context, session) 三元组
    """
    # 指纹与反检测由 common.browser_sync 三件套统一注入
    browser = create_browser(playwright, browser_config)
    context = create_browser_context(browser, browser_config)
    page = create_browser_page(context)
    session = NmpaDatasearchBrowser(context, page, browser_config, region_data=region_data, logger=logger)
    session.prepare_list_page(bootstrap_keyword)
    return browser, context, session


def process_nmpa_company_match_rows(
    cfg: DatabaseConfig,
    browser_config: BrowserConfig,
    save_path: Path,
    rows: list[dict[str, Any]],
    bootstrap_keyword: str,
    logger: logging.Logger,
    thread_id: int,
    *,
    fast_match_only: bool = False,
    pbar: Any = None,
    pbar_lock: threading.Lock | None = None,
    max_browser_restarts: int = MAX_BROWSER_RESTARTS,
    region_data: RegionJson | None = None,
) -> dict[str, int]:
    """单线程内逐条处理 NMPA 匹配、详情解析和 DB 回写.

    每条记录先检查 ``save_path/{clean_name}.html``；文件存在时直接解析并回写，
    不打开浏览器搜索。文件不存在时，每个线程默认只开启一次浏览器；
    单条失败时可重启浏览器并从当前记录重试。
    每完成一条记录（无论是否匹配成功）进度条 +1，postfix 展示已匹配数。

    Returns:
        inserted / skipped / error 计数
    """
    runtime = _NmpaBatchRuntime(pbar=pbar, pbar_lock=pbar_lock)
    browser: Any = None
    context: Any = None
    session: NmpaDatasearchBrowser | None = None

    with sync_playwright() as playwright:
        try:
            while runtime.row_index < len(rows):
                row = rows[runtime.row_index]
                record_id = int(row.get("id") or 0)
                clean_name = str(row.get("clean_name") or "").strip()

                # 详情 HTML 已存在时优先复用本地文件，避免重复打开浏览器搜索。
                try:
                    existing_outcome = load_existing_nmpa_detail_outcome(
                        clean_name,
                        save_path,
                        region_data=region_data,
                    )
                except Exception as exc:
                    logger.exception("  [线程{}] {}: 读取本地详情文件失败: {}", thread_id, clean_name, exc)
                    runtime.stats["error"] += 1
                    runtime.row_index += 1
                    _advance_pbar(runtime)
                    continue

                if existing_outcome is not None:
                    _finish_existing_detail_file_row(
                        cfg,
                        runtime,
                        record_id=record_id,
                        clean_name=clean_name,
                        outcome=existing_outcome,
                        logger=logger,
                        thread_id=thread_id,
                    )
                    continue

                if session is None:
                    # 首条或重启后：重新走完整 NMPA 引导进入列表页
                    try:
                        browser, context, session = _open_runtime_session(
                            playwright,
                            browser_config,
                            bootstrap_keyword,
                            logger,
                            region_data=region_data,
                        )
                    except NmpaBrowserStepError as exc:
                        browser, context, session = _close_runtime_session(browser, context)
                        # 引导阶段失败按可重启处理，不立即把剩余行全记 error
                        _mark_browser_failure_and_maybe_skip_row(
                            cfg,
                            runtime,
                            rows=rows,
                            clean_name=clean_name,
                            message=f"浏览器启动/引导异常: {exc}",
                            logger=logger,
                            thread_id=thread_id,
                            max_browser_restarts=max_browser_restarts,
                        )
                        continue
                    except Exception as exc:
                        logger.exception("  [线程{}] 浏览器启动失败: {}", thread_id, exc)
                        runtime.stats["error"] += len(rows) - runtime.row_index
                        break
                # 处理 NMPA 搜索结果
                try:
                    # 执行 NMPA 搜索
                    outcome = _run_nmpa_search_for_row(
                        session,
                        clean_name,
                        save_path,
                        fast_match_only=fast_match_only,
                    )
                except NmpaBrowserStepError as exc:
                    # 页面步骤超时：关会话后从当前 row_index 重试
                    browser, context, session = _close_runtime_session(browser, context)
                    _mark_browser_failure_and_maybe_skip_row(
                        cfg,
                        runtime,
                        rows=rows,
                        clean_name=clean_name,
                        message=str(exc),
                        logger=logger,
                        thread_id=thread_id,
                        max_browser_restarts=max_browser_restarts,
                    )
                    continue
                except Exception as exc:
                    # 浏览器异常：关会话后从当前 row_index 重试
                    browser, context, session = _close_runtime_session(browser, context)
                    _mark_browser_failure_and_maybe_skip_row(
                        cfg,
                        runtime,
                        rows=rows,
                        clean_name=clean_name,
                        message=f"浏览器异常: {exc}",
                        logger=logger,
                        thread_id=thread_id,
                        max_browser_restarts=max_browser_restarts,
                    )
                    continue

                # 处理 NMPA 搜索结果
                if outcome.status == "ok":
                    if outcome.matched_f0:
                        _finish_matched_row(
                            cfg,
                            runtime,
                            record_id=record_id,
                            clean_name=clean_name,
                            outcome=outcome,
                            logger=logger,
                            thread_id=thread_id,
                        )
                    else:
                        _finish_unmatched_row(
                            cfg,
                            runtime,
                            record_id=record_id,
                            clean_name=clean_name,
                            logger=logger,
                            thread_id=thread_id,
                            message=outcome.message or "无匹配结果",
                        )
                    continue

                if outcome.status == "no_data":
                    # 无数据：标记为已尝试
                    _finish_unmatched_row(
                        cfg,
                        runtime,
                        record_id=record_id,
                        clean_name=clean_name,
                        logger=logger,
                        thread_id=thread_id,
                        message=outcome.message or outcome.status,
                    )
                    continue

                if outcome.status in {"failed", "detail_failed"}:
                    # 搜索/详情失败可能留下脏页面，关闭后重开列表页再试当前条
                    browser, context, session = _close_runtime_session(browser, context)
                    _mark_browser_failure_and_maybe_skip_row(
                        cfg,
                        runtime,
                        rows=rows,
                        clean_name=clean_name,
                        message=outcome.message or outcome.status,
                        logger=logger,
                        thread_id=thread_id,
                        max_browser_restarts=max_browser_restarts,
                    )
                    continue

                _handle_unknown_outcome(
                    cfg,
                    runtime,
                    record_id=record_id,
                    clean_name=clean_name,
                    logger=logger,
                    thread_id=thread_id,
                    outcome=outcome,
                )
        finally:
            # 线程结束时无论成功失败都释放 Playwright 资源
            close_nmpa_datasearch_session(browser, context)

    return runtime.stats


# endregion
