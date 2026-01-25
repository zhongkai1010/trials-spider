"""任务拆分与进度更新。"""

import queue
from typing import Any, List, Tuple


def split_tasks(total_count: int, num_workers: int, start_index: int = 0) -> List[Tuple[int, int]]:
    """按总量与并发数分配任务区间（闭区间）。"""
    if total_count <= 0:
        return []
    if num_workers <= 0:
        num_workers = 1
    if num_workers >= total_count:
        return [(start_index + i, start_index + i) for i in range(total_count)]
    base = total_count // num_workers
    left = total_count % num_workers
    result = []
    s = start_index
    for i in range(num_workers):
        e = s + base - 1
        if i < left:
            e += 1
        result.append((s, e))
        s = e + 1
    return result


def progress_updater(pbar: Any, progress_queue: Any, total_files: int) -> None:
    """从 progress_queue 取数并更新 pbar。"""
    processed = 0
    while processed < total_files:
        try:
            signal = progress_queue.get(timeout=1)
            if signal is None:
                break
            processed += signal
            pbar.update(signal)
        except queue.Empty:
            continue
