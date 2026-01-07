"""
线程池工具模块（CFDI 下载版）

提供任务拆分功能，供 apps/cfdi_download 使用。
"""

from typing import List, Tuple


def split_tasks(
    total_count: int, num_workers: int, start_index: int = 0
) -> List[Tuple[int, int]]:
    """
    按总数量和并发数智能分配任务区间。

    Args:
        total_count: 要处理的数据总量
        num_workers: 并发数（线程数）
        start_index: 起始编号（默认为0）

    Returns:
        List[(start, end)]: 每个工作单元的任务区间（含起止，闭区间）
    """
    if total_count <= 0:
        return []

    if num_workers <= 0:
        num_workers = 1

    if num_workers >= total_count:
        # 如果并发数大于等于总数，每个工作单元处理一个项目
        return [(start_index + i, start_index + i) for i in range(total_count)]

    base_num = total_count // num_workers
    left = total_count % num_workers
    result = []
    start = start_index
    for i in range(num_workers):
        end = start + base_num - 1
        if i < left:
            end += 1
        result.append((start, end))
        start = end + 1
    return result

