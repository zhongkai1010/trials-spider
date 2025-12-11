from typing import List, Tuple


def split_index_range(
    max_index: int, num_workers: int, start_index: int = 1
) -> List[Tuple[int, int, int]]:
    """
    按最大索引和并发数智能分配任务区间。

    将索引范围 [start_index, max_index] 分配给 num_workers 个工作线程。
    分配策略：尽可能均匀分配，余数分配给前几个线程。

    Args:
        max_index: 最大索引值（包含）
        num_workers: 并发数（线程数）
        start_index: 起始索引值（默认 1）

    Returns:
        List[Tuple[int, int, int]]: 每个工作单元的任务区间列表，每个元素为 (worker_id, start_index, end_index)
            - worker_id: 工作线程 ID（从 1 开始）
            - start_index: 起始索引（包含）
            - end_index: 结束索引（包含）

    Example:
        >>> split_index_range(10, 3, start_index=1)
        [(1, 1, 4), (2, 5, 7), (3, 8, 10)]

        >>> split_index_range(5, 2, start_index=1)
        [(1, 1, 3), (2, 4, 5)]

    Note:
        - 如果 max_index < start_index，返回空列表
        - 如果 num_workers <= 0，返回空列表
        - 如果 num_workers >= 总数量，每个线程处理一个索引
    """
    total_count = max_index - start_index + 1
    if total_count <= 0 or num_workers <= 0:
        return []

    if num_workers >= total_count:
        # 如果并发数大于等于总数量，每个工作单元处理一个索引
        return [(i + 1, start_index + i, start_index + i) for i in range(total_count)]

    base_num = total_count // num_workers
    remainder = total_count % num_workers
    result = []
    current_start = start_index

    for worker_id in range(1, num_workers + 1):
        # 为前 remainder 个线程多分配 1 个
        count = base_num + (1 if worker_id <= remainder else 0)
        if count <= 0:
            continue

        end_index = current_start + count - 1
        # 确保不超过最大索引
        if end_index > max_index:
            end_index = max_index

        result.append((worker_id, current_start, end_index))
        current_start = end_index + 1

        # 如果已经分配完所有索引，提前退出
        if current_start > max_index:
            break

    return result
