"""CDE 单页抓取：跳转、取文件名、保存。"""

import logging
from pathlib import Path
from typing import Any, Tuple

from .browser import jump_to_page
from .file import get_filename, save_page


def scrape_single_page(
    page: Any,
    page_num: int,
    save_dir: Path,
    logger: logging.Logger,
) -> Tuple[bool, str]:
    """对当前页面执行：跳转到 page_num -> 取文件名 -> 保存。下一页由循环下次调用 gotopage(N+1)。

    Returns:
        (True, filepath) 成功；(False, "no_filename") 获取文件名失败。
    """
    jump_to_page(page, page_num, logger)
    filename = get_filename(page)
    if not filename:
        return (False, "no_filename")
    filepath = save_page(page, filename, save_dir)
    return (True, filepath)
