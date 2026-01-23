"""
文件处理相关辅助函数（apps 版）

提供文件列表获取、排序等功能。
"""

import logging
from pathlib import Path
from typing import List, Optional


def get_html_files(parser_path: Path) -> Optional[List[Path]]:
    """获取 HTML 文件列表

    Args:
        parser_path: 解析目录路径

    Returns:
        Optional[List[Path]]: HTML 文件列表，如果出错返回 None
    """
    try:
        if not parser_path.exists():
            return None

        if not parser_path.is_dir():
            return None

        # 使用 glob 获取所有 .html 文件（不递归）
        file_list = list(parser_path.glob("*.html"))
        # 只返回文件，不包含目录
        file_list = [f for f in file_list if f.is_file()]
        return file_list
    except (FileNotFoundError, NotADirectoryError, OSError):
        return None


def sort_file_list(
    file_list: List[Path],
    sort_by: str = "name",
    sort_order: str = "asc",
) -> List[Path]:
    """对文件列表进行排序

    Args:
        file_list: 文件列表
        sort_by: 排序依据，可选值：mtime（修改时间）、size（文件大小）、name（文件名）
        sort_order: 排序顺序，可选值：asc（升序）、desc（降序）

    Returns:
        List[Path]: 排序后的文件列表
    """
    if not file_list:
        return file_list

    # 确定排序键函数
    if sort_by == "mtime":
        # 按修改时间排序
        def key_func_mtime(path: Path) -> float:
            try:
                return path.stat().st_mtime
            except (OSError, FileNotFoundError):
                return 0.0

        key_func = key_func_mtime
    elif sort_by == "size":
        # 按文件大小排序
        def key_func_size(path: Path) -> int:
            try:
                return path.stat().st_size
            except (OSError, FileNotFoundError):
                return 0

        key_func = key_func_size
    elif sort_by == "name":
        # 按文件名排序（不区分大小写）
        def key_func_name(path: Path) -> str:
            return path.name.lower()

        key_func = key_func_name
    else:
        # 未知排序方式，返回原列表
        return file_list

    # 执行排序
    try:
        sorted_list = sorted(file_list, key=key_func, reverse=(sort_order == "desc"))
        return sorted_list
    except Exception:
        # 排序出错，返回原列表
        return file_list


def process_and_validate_file_list(
    file_list: Optional[List[Path]],
    logger: logging.Logger,
    sort_by: str = "name",
    sort_order: str = "asc",
) -> Optional[List[Path]]:
    """处理并验证文件列表（排序和空列表检查）

    此函数封装了文件列表的完整处理流程：
    1. 如果 sort_by 不是 "none"，对文件列表进行排序并记录日志
    2. 检查文件列表是否为空，如果为空则记录日志并返回 None

    Args:
        file_list: 文件列表，可能为 None
        logger: 日志对象
        sort_by: 排序字段，默认为 "name"
        sort_order: 排序顺序（"asc" 或 "desc"），默认为 "asc"

    Returns:
        Optional[List[Path]]: 处理后的文件列表，如果为空或输入为 None 则返回 None
    """
    if file_list is None:
        return None

    # 如果 sort_by 不是 "none"，对文件列表进行排序
    if sort_by and sort_by != "none":
        original_count = len(file_list)
        file_list = sort_file_list(file_list, sort_by, sort_order)
        logger.info(
            "文件排序: sort_by=%s, sort_order=%s, 原始文件数=%d",
            sort_by,
            sort_order,
            original_count,
        )

    # 检查文件列表是否为空
    if len(file_list) == 0:
        logger.info("没有文件需要处理")
        return None

    return file_list
