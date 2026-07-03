import re
from pathlib import Path
from typing import Any

from apps.cde_trial.utils.page import parse_from_html
from common.file import get_file_content
from common.log import Logger

# 带「总条数-页码-注册号」的文件名：{total}-{page}-{registration_number}.html
FILENAME_PATTERN = re.compile(r"^(\d+)-(\d+)-(.+)\.html$")


def list_html_paths_recursive_sorted(root: Path) -> list[Path]:
    """列出目录下所有 .html 文件路径（含子目录），按路径字符串排序。

    Args:
        root: 根目录；不是目录时返回空列表。

    Returns:
        排序后的 Path 列表。
    """
    if not root.is_dir():
        return []
    return sorted(root.rglob("*.html"))


def stem_to_reg_no(stem: str) -> str:
    """从文件名 stem 提取注册号。例如 33454-33454-CTR20130001 -> CTR20130001。"""
    return stem.rsplit("-", 1)[-1] if "-" in stem else stem


def collect_registration_numbers_from_download_dir(download_dir: Path) -> set[str]:
    """扫描 download_dir 顶层 ``*.html`` 文件名，提取登记号集合（不读文件内容）。

    文件名示例 ``35619-1-CTR20262592.html`` -> ``CTR20262592``。

    Args:
        download_dir: CDE 试验 HTML 下载目录（仅扫描该层，不递归子目录）。

    Returns:
        登记号集合；目录不存在时返回空集合。
    """
    if not download_dir.is_dir():
        return set()
    regs: set[str] = set()
    for path in download_dir.glob("*.html"):
        if not path.is_file():
            continue
        reg = stem_to_reg_no(path.stem)
        if reg:
            regs.add(reg)
    return regs


def build_reg_no_html_path_index(root: Path) -> dict[str, Path]:
    """扫描目录下所有 .html（含子目录），建立「注册号 -> 文件路径」索引。

    注册号由 ``stem_to_reg_no(path.stem)`` 得到（如 34163-20-CTR20261053 -> CTR20261053）。
    同一注册号出现多个文件时保留路径字典序最先的一条，并适合与主目录文件按注册号对齐。

    Args:
        root: 根目录（如较旧日期解压目录）。

    Returns:
        注册号到 Path 的映射；root 非目录时返回空 dict。
    """
    out: dict[str, Path] = {}
    if not root.is_dir():
        return out
    for path in sorted(root.rglob("*.html")):
        if not path.is_file():
            continue
        reg = stem_to_reg_no(path.stem)
        if reg in out:
            continue
        out[reg] = path
    return out


def parse_dir_html(
    dir_path: Path,
    registration_number: str,
    file_stem: str | None = None,
    logger: Logger | None = None,
) -> dict[str, Any] | None:
    """解析子目录下 HTML 文件，失败返回 None。

    Args:
        dir_path: 目录路径
        registration_number: 注册号（用于逻辑标识）
        file_stem: 文件名（不含 .html）；缺省时用 registration_number
        logger: 日志记录器；提供时以 warning 输出文件缺失，否则静默返回 None

    Returns:
        解析后的数据字典，失败返回 None
    """
    stem = file_stem if file_stem is not None else registration_number
    p = dir_path / f"{stem}.html"
    if not p.is_file():
        if logger is not None:
            logger.warning("文件不存在，文件路径：{}", p)
        return None
    try:
        html = get_file_content(str(p), encoding="utf-8")
        return parse_from_html(html)
    except (ValueError, OSError):
        return None


def parse_download_dir_files(download_dir: Path) -> dict[int, set[int]]:
    """解析 download_dir 下所有匹配「总条数-页码-注册号.html」的文件，按总条数分组得到已有页码集合。

    Returns:
        { total_in_file: set(page_num, ...), ... }
    """
    by_total: dict[int, set[int]] = {}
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


def collect_existing_old_page_numbers(download_dir: Path) -> set[int]:
    """从「总条数-页码-注册号.html」文件名中收集第二段页码（old_number_items）。"""
    pages: set[int] = set()
    if not download_dir.is_dir():
        return pages
    for path in download_dir.glob("*.html"):
        if not path.is_file():
            continue
        m = FILENAME_PATTERN.match(path.name)
        if m:
            pages.add(int(m.group(2)))
    return pages
