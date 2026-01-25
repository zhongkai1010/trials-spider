"""任务拆分。"""

from typing import List, Tuple


def split_page_range(start_page: int, end_page: int, num_workers: int) -> List[Tuple[int, int]]:
    """按页范围与并发数分配任务区间（闭区间）。"""
    total = end_page - start_page + 1
    if total <= 0:
        return []
    if num_workers <= 0:
        num_workers = 1
    if num_workers >= total:
        return [(start_page + i, start_page + i) for i in range(total)]
    base = total // num_workers
    left = total % num_workers
    result = []
    s = start_page
    for i in range(num_workers):
        e = s + base - 1
        if i < left:
            e += 1
        result.append((s, e))
        s = e + 1
    return result
