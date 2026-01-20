"""CDE 浏览器操作工具模块

提供页面跳转、链接点击等浏览器操作功能。
"""

import logging
import re
from typing import TYPE_CHECKING, Any, Dict, Tuple

from playwright.sync_api import sync_playwright

if TYPE_CHECKING:
    from playwright.sync_api import Page

from common.browser import (
    create_browser_context,
    create_browser_context_from_config,
    create_browser_page,
)


def jump_to_page(page: "Page", page_num: int, logger: logging.Logger) -> bool:
    """执行页面脚本跳转到指定页码

    Args:
        page: Playwright 页面对象
        page_num: 目标页码
        logger: 日志对象

    Returns:
        bool: 是否成功跳转
    """
    try:
        # 检查 gotopage 函数是否存在
        has_gotopage = page.evaluate("typeof gotopage !== 'undefined'")
        if has_gotopage:
            logger.info("执行页面脚本 gotopage(%d)", page_num)
            page.evaluate(f"gotopage({page_num})")
            # 等待页面加载完成
            page.wait_for_load_state("networkidle")
            logger.info("页面跳转完成，已跳转到第 %d 页", page_num)
            return True
        else:
            logger.warning("gotopage 函数不存在，跳过页面跳转")
            return False
    except Exception as e:
        logger.error("执行 gotopage(%d) 失败，错误 = %s", page_num, e, exc_info=True)
        return False


def get_total_pages(
    url: str, browser_config: Dict[str, Any], logger: logging.Logger
) -> int:
    """打开链接，获取总页数，关闭浏览器，返回总页数

    Args:
        url: 目标 URL
        browser_config: 浏览器配置字典
        logger: 日志对象

    Returns:
        int: 总页数，如果获取失败返回 0
    """
    total_pages = 0
    selector = "#toolbar_top > div > span:nth-child(2)"

    try:
        with sync_playwright() as playwright:
            # 创建浏览器和上下文
            browser, context = create_browser_context_from_config(
                playwright, browser_config
            )
            logger.info("浏览器和上下文创建成功")

            # 创建页面
            page = create_browser_page(context)

            # 打开链接
            page_timeout = browser_config.get("page_timeout", 60000)
            logger.info("打开链接，URL = %s", url)
            page.goto(
                url,
                wait_until="networkidle",
                timeout=page_timeout,
            )
            page.wait_for_load_state("networkidle")
            logger.info("链接打开成功")

            # 获取总页数
            try:
                element = page.locator(selector).first
                if element.count() > 0:
                    text_content = element.text_content()
                    if text_content:
                        # 从文本中提取数字（例如："共 100 页" -> 100）
                        numbers = re.findall(r"\d+", text_content)
                        if numbers:
                            total_pages = int(numbers[-1])  # 取最后一个数字
                            logger.info("获取总页数成功，总页数 = %d", total_pages)
                        else:
                            logger.warning(
                                "无法从文本中提取数字，文本 = %s", text_content
                            )
                    else:
                        logger.warning("选择器 '%s' 的文本内容为空", selector)
                else:
                    logger.warning("未找到选择器 '%s' 对应的元素", selector)
            except Exception as e:
                logger.error("获取总页数失败，错误 = %s", e, exc_info=True)

            # 关闭浏览器
            browser.close()
            logger.info("浏览器已关闭")

    except Exception as e:
        logger.error("获取总页数过程失败，错误 = %s", e, exc_info=True)

    return total_pages


def open_browser_and_goto(
    playwright: Any,
    browser_config: Dict[str, Any],
    url: str,
) -> Tuple[Any, Any, Any]:
    """创建浏览器、上下文和页面，打开 URL 并等待加载。返回 (browser, context, page)。"""
    browser, context = create_browser_context_from_config(playwright, browser_config)
    page = create_browser_page(context)
    page_timeout = browser_config.get("page_timeout", 60000)
    page.goto(url, wait_until="networkidle", timeout=page_timeout)
    return (browser, context, page)


def create_context_and_goto(
    browser: Any,
    browser_config: Dict[str, Any],
    url: str,
) -> Tuple[Any, Any]:
    """从已有浏览器创建独立 Context 与 Page，打开 URL。供浏览器池使用。返回 (context, page)。"""
    context = create_browser_context(
        browser,
        viewport_width=browser_config.get("viewport_width", 1920),
        viewport_height=browser_config.get("viewport_height", 1080),
        locale=browser_config.get("locale", "zh-CN"),
        timezone_id=browser_config.get("timezone", "Asia/Shanghai"),
        permissions=browser_config.get("permissions", ["geolocation"]),
    )
    page = create_browser_page(context)
    page_timeout = browser_config.get("page_timeout", 60000)
    page.goto(url, wait_until="networkidle", timeout=page_timeout)
    return (context, page)
