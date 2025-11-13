"""线程和进程池工具模块

提供线程池和进程池的任务分配、执行和进度显示功能。
"""

from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from typing import List, Tuple, Callable, Any, Optional


def split_tasks(
    total_count: int, num_workers: int, start_index: int = 1
) -> List[Tuple[int, int]]:
    """
    按总数量和并发数智能分配任务区间。

    Args:
        total_count: 要处理的数据总量或页数
        num_workers: 并发数（线程或进程）
        start_index: 起始编号(如页码/索引, 默认为1)
    Returns:
        List[(start, end)]: 每个工作单元的任务区间(含起止, 闭区间)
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


def split_page_range(
    start_page: int, end_page: int, num_workers: int
) -> List[Tuple[int, int]]:
    """
    按起始页、结束页与并发数智能分配任务区间。

    Args:
        start_page: 起始页码（含）
        end_page: 结束页码（含）
        num_workers: 并发数（线程或进程）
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

    # 使用 split_tasks 函数，传入起始页
    return split_tasks(total_count, num_workers, start_index=start_page)


def run_with_thread_pool(
    tasks: List[Tuple],
    fn: Callable[..., Any],
    max_workers: int = 5,
    desc: Optional[str] = None,
    show_progress: bool = True,
) -> List[Any]:
    """
    多线程并发调度执行任务，各任务(参数tuple)交由fn执行，返回所有结果。

    Args:
        tasks: List[Tuple]，每个元素是fn的参数元组
        fn: 任务处理函数, 需兼容 *args 方式，异常由函数内部处理
        max_workers: 最大并发线程数
        desc: 任务描述（保留参数，用于兼容性，当前未使用）
        show_progress: 是否显示进度条（保留参数，用于兼容性，当前未使用）
    Returns:
        results: List[Any]，函数返回的结果列表
    Raises:
        KeyboardInterrupt: 当用户中断（Ctrl+C）时抛出
    """
    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_task = {executor.submit(fn, *args): args for args in tasks}
        try:
            for future in as_completed(future_to_task):
                res = future.result()
                results.append(res)
        except KeyboardInterrupt:
            # 取消所有未完成的任务
            for f in future_to_task:
                f.cancel()
            raise

    return results


def run_with_process_pool(
    tasks: List[Tuple],
    fn: Callable[..., Any],
    max_workers: int = 5,
    desc: Optional[str] = None,
    show_progress: bool = True,
    progress_callback: Optional[Callable[[Any], None]] = None,
) -> List[Any]:
    """
    多进程并发调度执行任务，各任务(参数tuple)交由fn执行，返回所有结果。

    Args:
        tasks: List[Tuple]，每个元素是fn的参数元组
        fn: 任务处理函数, 需兼容 *args 方式，异常由函数内部处理
        max_workers: 最大并发进程数
        desc: 任务描述（保留参数，用于兼容性，当前未使用）
        show_progress: 是否显示进度条（保留参数，用于兼容性，当前未使用）
        progress_callback: 可选的进度回调函数，每次任务完成时调用，参数为任务结果
    Returns:
        results: List[Any]，函数返回的结果列表
    Raises:
        KeyboardInterrupt: 当用户中断（Ctrl+C）时抛出
        SystemExit: 当系统退出时抛出
    """
    results = []
    executor = None
    try:
        executor = ProcessPoolExecutor(max_workers=max_workers)
        future_to_task = {executor.submit(fn, *args): args for args in tasks}
        for future in as_completed(future_to_task):
            try:
                res = future.result()
                results.append(res)
                # 如果提供了进度回调函数，调用它
                if progress_callback:
                    progress_callback(res)
            except KeyboardInterrupt:
                # 取消所有未完成的任务
                for f in future_to_task:
                    f.cancel()
                # 等待已提交的任务完成或取消
                if executor:
                    executor.shutdown(wait=False)
                raise
    except KeyboardInterrupt:
        # 确保资源清理
        if executor:
            executor.shutdown(wait=False)
        raise
    finally:
        # 确保 executor 被正确关闭
        if executor:
            executor.shutdown(wait=True)

    return results
