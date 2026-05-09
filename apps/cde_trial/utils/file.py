import re
from pathlib import Path
from typing import Any, Dict, Set

from common.file import get_file_content
from utils.page import parse_from_html

# 带「总条数-页码-注册号」的文件名：{total}-{page}-{registration_number}.html
FILENAME_PATTERN = re.compile(r"^(\d+)-(\d+)-(.+)\.html$")


def stem_to_reg_no(stem: str) -> str:
    """从文件名 stem 提取注册号。例如 33454-33454-CTR20130001 -> CTR20130001。"""
    return stem.rsplit("-", 1)[-1] if "-" in stem else stem


def parse_dir_html(
    dir_path: Path,
    registration_number: str,
    file_stem: str | None = None,
) -> Dict[str, Any] | None:
    """解析子目录下 HTML 文件，失败返回 None。

    Args:
        dir_path: 目录路径
        registration_number: 注册号（用于逻辑标识）
        file_stem: 文件名（不含 .html）；缺省时用 registration_number

    Returns:
        解析后的数据字典，失败返回 None
    """
    stem = file_stem if file_stem is not None else registration_number
    p = dir_path / f"{stem}.html"
    if not p.is_file():
        print(f"文件不存在，文件路径：{p}")
        return None
    try:
        html = get_file_content(str(p), encoding="utf-8")
        return parse_from_html(html)
    except (ValueError, OSError):
        return None


def parse_download_dir_files(download_dir: Path) -> Dict[int, Set[int]]:
    """解析 download_dir 下所有匹配「总条数-页码-注册号.html」的文件，按总条数分组得到已有页码集合。

    Returns:
        { total_in_file: set(page_num, ...), ... }
    """
    by_total: Dict[int, Set[int]] = {}
    if not download_dir.exists() or not download_dir.is_dir():
        return by_total
    for path in download_dir.glob("*.html"):
        if not path.is_file():
            continue
        m = FILENAME_PATTERN.match(path.name)
        if not m:
            continue
        total_in_file = int(m.group(1))
        page_num = int(m.group(2))
        if total_in_file not in by_total:
            by_total[total_in_file] = set()
        by_total[total_in_file].add(page_num)
    return by_total
