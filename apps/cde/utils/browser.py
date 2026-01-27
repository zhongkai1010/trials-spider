"""CDE 浏览器操作工具模块

基于 common.async_browser，仅保留 CDE 专用：get_trial_total_count_async、jump_to_page_async、
create_context_and_goto_async。重复的 launch/context/page 逻辑已移除。
"""

import logging
import re
from typing import Any, Dict, Tuple

from playwright.async_api import async_playwright

from common.async_browser import (
    create_browser_context_async,
    create_browser_context_from_config_async,
    create_browser_page_async,
    get_element_by_selector,
)


async def get_trial_total_count_async(browser_config: Dict[str, Any], logger: logging.Logger) -> int:
    """打开 CDE 临床试验列表页，获取总记录数（异步）。使用 common.async_browser。

    说明：
    - URL 固定为：http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml
    - CDE 的 gotopage(n) 对应第 n 条记录详情，因此这里的"总页数"即"总记录数"

    Returns:
        总记录数（失败返回 0）
    """
    # CDE 临床试验列表页 URL（固定值）
    url = "http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml"
    total_pages = 0
    selector = "#toolbar_top > div > span:nth-child(2)"

    try:
        async with async_playwright() as p:
            browser, context = await create_browser_context_from_config_async(p, browser_config)
            page = await create_browser_page_async(context)

            page_timeout = browser_config.get("page_timeout", 60000)
            logger.info("打开链接，URL = %s", url)
            await page.goto(url, wait_until="networkidle", timeout=page_timeout)
            await page.wait_for_load_state("networkidle")
            logger.info("链接打开成功")

            try:
                loc = get_element_by_selector(page, selector).first
                if await loc.count() > 0:
                    text_content = await loc.text_content()
                    if text_content:
                        numbers = re.findall(r"\d+", text_content)
                        if numbers:
                            total_pages = int(numbers[-1])
                            logger.info("获取总记录数成功，总记录数 = %d", total_pages)
                        else:
                            logger.warning("无法从文本中提取数字，文本 = %s", text_content)
                    else:
                        logger.warning("选择器 '%s' 的文本内容为空", selector)
                else:
                    logger.warning("未找到选择器 '%s' 对应的元素", selector)
            except Exception as e:
                logger.error("获取总记录数失败，错误 = %s", e, exc_info=True)

            await browser.close()
            logger.info("浏览器已关闭")

    except Exception as e:
        logger.error("获取总记录数过程失败，错误 = %s", e, exc_info=True)

    return total_pages


async def jump_to_page_async(page: Any, page_num: int, logger: logging.Logger) -> bool:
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
                logger.warning("执行 gotopage(%d) 时页面正在导航，等待页面稳定后重试", page_num)
                # 等待页面稳定后重试一次
                try:
                    await page.wait_for_load_state("networkidle", timeout=10000)
                    has_gotopage = await page.evaluate("typeof gotopage !== 'undefined'")
                except Exception as retry_error:
                    logger.error("重试检查 gotopage 函数失败，错误 = %s", retry_error, exc_info=True)
                    return False
            else:
                # 其他异常直接抛出
                raise

        if has_gotopage:
            logger.info("执行页面脚本 gotopage(%d)", page_num)
            try:
                await page.evaluate(f"gotopage({page_num})")
                await page.wait_for_load_state("networkidle")
                logger.info("页面跳转完成，已跳转到第 %d 页", page_num)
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
                        logger.info("页面跳转完成（重试后），已跳转到第 %d 页", page_num)
                        return True
                    except Exception as retry_error:
                        logger.error("重试执行 gotopage(%d) 失败，错误 = %s", page_num, retry_error, exc_info=True)
                        return False
                else:
                    raise
        else:
            logger.warning("gotopage 函数不存在，跳过页面跳转")
            return False
    except Exception as e:
        logger.error("执行 gotopage(%d) 失败，错误 = %s", page_num, e, exc_info=True)
        return False


async def create_context_and_goto_async(
    browser: Any,
    browser_config: Dict[str, Any],
    url: str,
) -> Tuple[Any, Any]:
    """从已有浏览器创建 Context 与 Page，打开 URL（异步）。返回 (context, page)。使用 common.async_browser。"""
    context = await create_browser_context_async(
        browser,
        viewport_width=browser_config.get("viewport_width", 1920),
        viewport_height=browser_config.get("viewport_height", 1080),
        locale=browser_config.get("locale", "zh-CN"),
        timezone_id=browser_config.get("timezone", "Asia/Shanghai"),
        permissions=browser_config.get("permissions", ["geolocation"]),
    )
    page = await create_browser_page_async(context)
    page_timeout = browser_config.get("page_timeout", 60000)
    await page.goto(url, wait_until="networkidle", timeout=page_timeout)
    return (context, page)
