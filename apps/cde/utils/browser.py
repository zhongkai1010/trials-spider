"""CDE 浏览器操作工具模块

基于 common.browser_asyn，仅保留 CDE 专用：get_trial_total_count_async、jump_to_page_async、
fetch_single_page_once。重复的 launch/context/page 逻辑已移除。
"""

import logging
import re
from typing import Optional

from playwright.async_api import Page, async_playwright

from apps.cde.utils.check import is_html_complete
from common.browser import BrowserConfig
from common.browser_asyn import create_browser, create_context_and_goto
from common.file import sanitize_filename


async def get_registration_number_by_locator(page: Page) -> str:
    """从页面中获取并格式化文件名（异步）。优先从 collapseOne 获取，若无则从 collapseTwo 的 td 遍历。"""
    loc1 = page.locator("#collapseOne > div > table > tbody > tr:nth-child(1) > td:nth-child(2)")
    if await loc1.count() > 0:
        text = await loc1.first.text_content()
        if text:
            filename = text.strip()
            if filename:
                filename = sanitize_filename(filename)
                if filename:
                    return filename
    loc2 = page.locator("#collapseTwo > div > table:nth-child(2) > tbody > tr:nth-child(1) > td")
    n = await loc2.count()
    for i in range(n):
        text = await loc2.nth(i).text_content()
        if text is None:
            continue
        filename = text.strip()
        if not filename:
            continue
        filename = sanitize_filename(filename)
        if filename:
            return filename
    return ""


async def get_total_items_by_locator(page: Page) -> int:
    """从页面 toolbar 获取总条数（异步）。

    CDE 详情页显示「目前是第 X 个试验/共 Y 个试验」，两个数字在 span.f00 中。
    第一页无「上一个」按钮时，div.row 子元素为 [span, span, a]，span:nth-child(3) 不存在；
    非第一页为 [a, span, span, a]。因此用 span.f00 取最后一个（始终为总数）更稳健。
    """
    for selector in (
        "#toolbar_top span.f00",
        "#toolbar_bottom span.f00",
    ):
        loc = page.locator(selector)
        count = await loc.count()
        if count > 0:
            # 最后一个 span.f00 始终是「共 Y 个试验」中的总数
            text_content = await loc.nth(count - 1).text_content()
            if text_content:
                numbers = re.findall(r"\d+", text_content)
                if numbers:
                    return int(numbers[-1])
    return 0


async def get_current_number_by_locator(page: Page) -> int:
    """从页面 toolbar 获取当前条号（异步）。span.f00 的第一个为「第 X 个试验」中的当前号。"""
    for selector in (
        "#toolbar_top span.f00",
        "#toolbar_bottom span.f00",
    ):
        loc = page.locator(selector)
        if await loc.count() > 0:
            text_content = await loc.first.text_content()
            if text_content:
                numbers = re.findall(r"\d+", text_content)
                if numbers:
                    return int(numbers[-1])
    return 0


async def _fetch_single_page_content_once(
    page: Page,
    page_num: int,
    logger: logging.Logger,
) -> tuple[str, int, int, str]:
    """单次尝试抓取一页（无重试）。失败时抛出 RuntimeError。"""
    if page_num != 1:
        jump_ok = await jump_to_page_async(page, page_num, logger)
        if not jump_ok:
            raise RuntimeError("跳转页面失败")
        await page.wait_for_load_state("networkidle")

    registration_number = await get_registration_number_by_locator(page)
    if not registration_number:
        raise RuntimeError("未获取到注册号")

    new_total_items = await get_total_items_by_locator(page)
    if new_total_items == 0:
        raise RuntimeError("未获取到总记录数")

    new_number_items = await get_current_number_by_locator(page)
    if new_number_items == 0:
        raise RuntimeError("未获取到当前条号")

    html_content = await page.content()
    if not is_html_complete(html_content):
        raise RuntimeError("内容不完整")

    return registration_number, new_total_items, new_number_items, html_content


async def fetch_single_page_content(
    page: Page,
    page_num: int,
    logger: logging.Logger,
    page_timeout: int,
    max_retries: int,
) -> tuple[str, int, int, str]:
    """抓取一页内容，失败时刷新页面后重试，最多重试 max_retries 次（共 max_retries+1 次尝试）。

    Args:
        page: 页面实例
        page_num: 页码
        logger: 日志记录器
        page_timeout: 页面超时（毫秒）
        max_retries: 最大重试次数（0 表示不重试，仅尝试 1 次）

    Returns:
        tuple[str, int, int, str]: 注册号、新总记录数、新当前条号、页面 HTML 内容

    Raises:
        RuntimeError: 所有尝试均失败时抛出最后一次的异常
    """
    last_error: Exception = RuntimeError("未知错误")
    for attempt in range(max_retries + 1):
        if attempt > 0:
            logger.debug(
                "第 %d 页获取失败，刷新页面重试（%d/%d）",
                page_num,
                attempt,
                max_retries,
            )
            try:
                await page.reload(wait_until="networkidle", timeout=page_timeout)
            except Exception as e:  # noqa: BLE001
                logger.debug("第 %d 页刷新页面异常: %s", page_num, e)
                last_error = e
                if attempt < max_retries:
                    continue
                raise RuntimeError("刷新页面失败") from e

        try:
            return await _fetch_single_page_content_once(page, page_num, logger)
        except RuntimeError as e:
            last_error = e
            if attempt < max_retries:
                continue
            raise
    raise last_error


async def fetch_single_page_once(
    page: Page,
    page_num: int,
    logger: logging.Logger,
    range_id: str,
    total_items: Optional[int] = None,
) -> tuple[bool, str, str]:
    """单次尝试抓取一页（不包含刷新重试逻辑）。

    Args:
        page: 页面实例
        total_pages: 总页数
        page_num: 页码
        logger: 日志记录器
        range_id: 范围 ID

    Returns:
        tuple[bool, str, str]: 结果
        - ok: 是否成功
        - filename: 文件名
        - html_or_message: 页面 HTML 内容或错误信息
    """

    # 1. 跳转到指定页
    if page_num != 1:
        jump_ok = await jump_to_page_async(page, page_num, logger)
        if not jump_ok:
            return False, "", "跳转页面失败"
    else:
        await page.wait_for_load_state("networkidle")

    # 2. 获取注册号
    registration_number = await get_registration_number_by_locator(page)
    if not registration_number:
        return False, "", "未获取到注册号"

    new_total_items = await get_total_items_by_locator(page)
    if new_total_items == 0:
        return False, "", "未获取到总记录数"

    new_number_items = await get_current_number_by_locator(page)
    if new_number_items == 0:
        return False, "", "未获取到当前条号"

    # 3. 获取并校验 HTML 内容
    try:
        html_content = await page.content()
    except Exception as e:
        logger.debug(
            "任务 %s: 第 %d 页获取页面内容异常: %s",
            range_id,
            page_num,
            e,
        )
        return False, registration_number, "获取页面内容异常"

    if not is_html_complete(html_content):
        return False, registration_number, "内容不完整"

    # 5. 生成文件名
    if total_items is None:
        filename = f"{registration_number}.html"
    else:
        diff_total_items = new_total_items - total_items
        old_number_items = new_number_items - diff_total_items
        filename = f"{total_items}-{old_number_items}-{registration_number}.html"

    return True, filename, html_content


async def get_trial_total_items(
    url: str,
    browser_config: BrowserConfig,
    logger: logging.Logger,
    max_refresh_retries: int = 2,
) -> int:
    """打开 CDE 临床试验列表页，获取总记录数（异步）。使用 common.browser_asyn。

    说明：
    - URL 固定为：http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml
    - CDE 的 gotopage(n) 对应第 n 条记录详情，因此这里的"总页数"即"总记录数"
    - 若获取元素失败，按 max_refresh_retries 次数刷新页面后重试

    Args:
        url: 列表页 URL
        browser_config: 浏览器配置
        logger: 日志
        max_refresh_retries: 获取失败时刷新重试次数（默认 2，即最多共 3 次尝试）

    Returns:
        总记录数（失败返回 0）
    """
    total_pages = 0
    selector = "#toolbar_top span.f00"  # 最后一个 span.f00 为总数，与 get_total_items_by_locator 一致
    page_timeout = getattr(browser_config, "page_timeout", 30000)

    try:
        async with async_playwright() as p:
            browser = await create_browser(p, browser_config)
            context, page, _response = await create_context_and_goto(browser, browser_config, url)
            try:
                for attempt in range(max_refresh_retries + 1):
                    if attempt > 0:
                        logger.debug(
                            "get_trial_total_items: 第 %d 次获取失败，刷新页面重试（%d/%d）",
                            attempt,
                            attempt,
                            max_refresh_retries,
                        )
                        try:
                            await page.reload(wait_until="networkidle", timeout=page_timeout)
                        except Exception as e:
                            logger.debug("get_trial_total_items: 刷新页面异常: %s", e)
                            if attempt < max_refresh_retries:
                                continue
                            break

                    try:
                        loc = page.locator(selector)
                        loc_count = await loc.count()
                        if loc_count > 0:
                            text_content = await loc.nth(loc_count - 1).text_content()
                            if text_content:
                                numbers = re.findall(r"\d+", text_content)
                                if numbers:
                                    total_pages = int(numbers[-1])
                                    break
                                logger.warning(
                                    "get_trial_total_items: 无法从文本中提取数字，文本 = %s",
                                    text_content,
                                )
                            else:
                                logger.warning(
                                    "get_trial_total_items: 选择器 '%s' 的文本内容为空",
                                    selector,
                                )
                        else:
                            logger.warning(
                                "get_trial_total_items: 未找到选择器 '%s' 对应的元素",
                                selector,
                            )
                    except Exception as e:
                        logger.error(
                            "get_trial_total_items: 获取总记录数失败，错误 = %s",
                            e,
                            exc_info=True,
                        )
                        if attempt >= max_refresh_retries:
                            break
            finally:
                await browser.close()

    except Exception as e:
        logger.error("get_trial_total_items: 获取总记录数过程失败，错误 = %s", e, exc_info=True)

    return total_pages


async def jump_to_page_async(page: Page, page_num: int, logger: logging.Logger) -> bool:
    """执行页面脚本跳转到指定页码（异步）。CDE 专用，依赖 gotopage。"""
    try:
        # 在执行 evaluate 之前，确保页面已经完全加载且稳定
        # 这可以避免 "Execution context was destroyed" 错误
        try:
            await page.wait_for_load_state("domcontentloaded", timeout=5000)
        except Exception:
            # 如果等待超时，继续执行（页面可能已经加载完成）
            pass

        # 检查 gotopage 函数是否存在
        # 使用 try-except 捕获导航异常
        try:
            has_gotopage = await page.evaluate("typeof gotopage !== 'undefined'")
        except Exception as nav_error:
            # 捕获导航相关的异常（如 Execution context was destroyed）
            error_msg = str(nav_error)
            if "Execution context was destroyed" in error_msg or "navigation" in error_msg.lower():
                logger.warning("gotopage(%d) 执行时页面正在导航，等待页面稳定后重试", page_num)
                # 等待页面稳定后重试一次
                try:
                    await page.wait_for_load_state("networkidle", timeout=10000)
                    has_gotopage = await page.evaluate("typeof gotopage !== 'undefined'")
                except Exception as retry_error:
                    logger.error("重试检查 gotopage(%d) 函数失败，错误 = %s", page_num, retry_error, exc_info=True)
                    return False
            else:
                # 其他异常直接抛出
                raise

        if has_gotopage:
            try:
                await page.evaluate(f"gotopage({page_num})")
                await page.wait_for_load_state("networkidle")
                return True
            except Exception as eval_error:
                error_msg = str(eval_error)
                if "Execution context was destroyed" in error_msg or "navigation" in error_msg.lower():
                    logger.warning("执行 gotopage(%d) 时页面正在导航，等待后重试", page_num)
                    # 等待页面稳定后重试
                    try:
                        await page.wait_for_load_state("networkidle", timeout=10000)
                        await page.evaluate(f"gotopage({page_num})")
                        await page.wait_for_load_state("networkidle")
                        return True
                    except Exception as retry_error:
                        logger.error("重试执行 gotopage(%d) 失败，错误 = %s", page_num, retry_error, exc_info=True)
                        return False
                else:
                    raise
        else:
            logger.debug("gotopage(%d) 函数不存在，跳过页面跳转", page_num)
            return False
    except Exception as e:
        logger.error("执行 gotopage(%d) 失败，错误 = %s", page_num, e, exc_info=True)
        return False
