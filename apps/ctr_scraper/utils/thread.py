"""
线程池工具模块（apps 版）

提供任务拆分和线程池调度功能，供 apps/ctr_scraper 使用。
"""

from typing import List, Tuple


def split_page_range(
    start_page: int, end_page: int, num_workers: int
) -> List[Tuple[int, int]]:
    """
    按起始页、结束页与并发数智能分配任务区间。

    Args:
        start_page: 起始页码（含）
        end_page: 结束页码（含）
        num_workers: 并发数（线程数）

    Returns:
        List[(start, end)]: 每个工作单元的任务区间（含起止，闭区间）

    示例:
        split_page_range(100, 110, 2)
        # 返回: [(100, 105), (106, 110)]

        split_page_range(1, 10, 3)
        # 返回: [(1, 4), (5, 7), (8, 10)]
    """
    total_count = end_page - start_page + 1
    if total_count <= 0:
        return []

    if num_workers <= 0:
        num_workers = 1

    if num_workers >= total_count:
        # 如果并发数大于等于总页数，每个工作单元处理一页
        return [(start_page + i, start_page + i) for i in range(total_count)]

    base_num = total_count // num_workers
    left = total_count % num_workers
    result = []
    start = start_page
    for i in range(num_workers):
        end = start + base_num - 1
        if i < left:
            end += 1
        result.append((start, end))
        start = end + 1
    return result
