import re
from pathlib import Path
from typing import Dict, Set

# 带「总条数-页码-注册号」的文件名：{total}-{page}-{registration_number}.html
FILENAME_PATTERN = re.compile(r"^(\d+)-(\d+)-(.+)\.html$")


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
