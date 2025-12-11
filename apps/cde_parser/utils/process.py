"""
进程/任务调度工具（apps 版）

提供任务拆分和进程池调度功能，供 apps/cde_parser 使用。
"""

from typing import List, Tuple, Any

from utils.constants import PROGRESS_UPDATE_TIMEOUT


def split_tasks(
    total_count: int, num_workers: int, start_index: int = 0
) -> List[Tuple[int, int]]:
    """
    按总数量和并发数智能分配任务区间。

    Args:
        total_count: 要处理的数据总量
        num_workers: 并发数（进程数）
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


def progress_updater(pbar: Any, progress_queue: Any, total_files: int) -> None:
    """
    进度更新线程函数，从队列中读取进度更新信号并更新进度条

    Args:
        pbar: tqdm 进度条对象
        progress_queue: 进度队列（Manager().Queue()）
        total_files: 总文件数
    """
    processed_count = 0
    while processed_count < total_files:
        try:
            # 从队列中获取进度更新信号（阻塞等待）
            signal = progress_queue.get(timeout=PROGRESS_UPDATE_TIMEOUT)
            if signal is None:  # 结束信号
                break
            processed_count += signal
            pbar.update(signal)
        except Exception:
            # 超时或其他异常，继续循环
            continue
