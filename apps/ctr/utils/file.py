"""文件列表、排序等。"""

import logging
from pathlib import Path
from typing import List, Optional


def get_html_files(parser_path: Path) -> Optional[List[Path]]:
    """获取目录下 .html 文件列表。"""
    try:
        if not parser_path.exists() or not parser_path.is_dir():
            return None
        return [f for f in parser_path.glob("*.html") if f.is_file()]
    except (FileNotFoundError, NotADirectoryError, OSError):
        return None


def sort_file_list(
    file_list: List[Path],
    sort_by: str = "name",
    sort_order: str = "asc",
) -> List[Path]:
    """排序：sort_by 可选 name/mtime/size，sort_order 可选 asc/desc。"""
    if not file_list:
        return file_list
    if sort_by == "mtime":
        key = lambda p: p.stat().st_mtime if p.exists() else 0.0
    elif sort_by == "size":
        key = lambda p: p.stat().st_size if p.exists() else 0
    elif sort_by == "name":
        key = lambda p: p.name.lower()
    else:
        return file_list
    return sorted(file_list, key=key, reverse=(sort_order == "desc"))


def process_and_validate_file_list(
    file_list: Optional[List[Path]],
    logger: logging.Logger,
    sort_by: str = "name",
    sort_order: str = "asc",
) -> Optional[List[Path]]:
    """排序并校验；空或 None 返回 None。"""
    if file_list is None:
        return None
    if sort_by and sort_by != "none":
        file_list = sort_file_list(file_list, sort_by, sort_order)
    if len(file_list) == 0:
        logger.info("  没有文件需要处理")
        return None
    return file_list
