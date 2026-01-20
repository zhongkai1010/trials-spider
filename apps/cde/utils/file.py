"""文件操作工具模块

提供页面内容保存、文件名处理等功能（异步 API）。
"""

import asyncio
from pathlib import Path
from typing import Any

from common.file import sanitize_filename


async def _get_filename_once_async(page: Any) -> str:
    """从页面中获取并格式化文件名（单次，异步）。"""
    locator = page.locator(
        "#collapseTwo > div > table:nth-child(2) > tbody > tr:nth-child(1) > td"
    )
    n = await locator.count()
    for i in range(n):
        text = await locator.nth(i).text_content()
        if text is None:
            continue
        filename = text.strip()
        if not filename:
            continue
        filename = sanitize_filename(filename)
        if filename:
            return filename
    return ""


async def get_filename_async(page: Any, retry_limit: int = 3) -> str:
    """从页面中获取并格式化文件名（异步）。按 filename_retry_limit 重试，共 1+retry_limit 次。"""
    for attempt in range(1 + retry_limit):
        filename = await _get_filename_once_async(page)
        if filename:
            return filename
        if attempt < retry_limit:
            await asyncio.sleep(0.2)
    return ""


async def save_page_async(page: Any, filename: str, save_dir: Path) -> str:
    """保存页面内容到文件（异步）。"""
    save_dir.mkdir(parents=True, exist_ok=True)
    content = await page.content()
    filepath = save_dir / f"{filename}.html"
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)
    return str(filepath)
