from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from typing import List, Tuple, Callable, Any, Dict, Optional
import time


def calculate_thread_tasks(
    total_count: int, thread_count: int, start_index: int = 1
) -> List[Tuple[int, int]]:
    """
    按总数量(total_count)与线程数(thread_count)智能分配任务区间。

    Args:
        total_count: 要处理的数据总量或页数
        thread_count: 并发线程数
        start_index: 起始编号(如页码/索引, 默认为1)
    Returns:
        List[(start, end)]: 每个线程的任务(含起止, 闭区间)
    """
    if total_count <= 0:
        return []

    if thread_count <= 0:
        thread_count = 1

    if thread_count >= total_count:
        # 如果线程数大于等于总数，每个线程处理一个项目
        return [(start_index + i, start_index + i) for i in range(total_count)]

    base_num = total_count // thread_count
    left = total_count % thread_count
    result = []
    start = start_index
    for i in range(thread_count):
        end = start + base_num - 1
        if i < left:
            end += 1
        result.append((start, end))
        start = end + 1
    return result


def calculate_page_range_tasks(
    start_page: int, end_page: int, thread_count: int
) -> List[Tuple[int, int]]:
    """
    按起始页、结束页与线程数智能分配任务区间。

    Args:
        start_page: 起始页码（含）
        end_page: 结束页码（含）
        thread_count: 并发线程数
    Returns:
        List[(start, end)]: 每个线程的任务区间（含起止，闭区间）

    示例:
        calculate_page_range_tasks(100, 110, 2)
        # 返回: [(100, 105), (106, 110)]

        calculate_page_range_tasks(1, 10, 3)
        # 返回: [(1, 4), (5, 7), (8, 10)]
    """
    total_count = end_page - start_page + 1
    if total_count <= 0:
        return []

    if thread_count <= 0:
        thread_count = 1

    if thread_count >= total_count:
        # 如果线程数大于等于总页数，每个线程处理一页
        return [(start_page + i, start_page + i) for i in range(total_count)]

    # 使用原有的 calculate_thread_tasks 函数，传入起始页
    return calculate_thread_tasks(total_count, thread_count, start_index=start_page)


def run_thread_pool_tasks(
    tasks: List[Tuple],
    fn: Callable[..., Any],
    max_workers: int = 5,
) -> List[Dict]:
    """
    多线程并发调度执行任务，各任务(参数tuple)交由fn, 自动捕获异常与输出，返回所有成功结果。适用于任何并行型任务。

    Args:
        tasks: List[Tuple]，每个元素是fn的参数元组
        fn: 任务处理函数, 需兼容 *args 方式
        max_workers: 最大并发线程数
    Returns:
        results: List[Dict|Any]，函数返回的结果列表
    """
    start_time = time.time()
    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_task = {executor.submit(fn, *args): args for args in tasks}
        for future in as_completed(future_to_task):
            args = future_to_task[future]
            try:
                res = future.result()
                results.append(res)
            except (ValueError, TypeError, RuntimeError, OSError) as e:
                print(f"任务 {args} 发生异常 [{type(e).__name__}]: {e}")
            except Exception as e:  # pylint: disable=broad-except
                # 捕获其他未知异常，避免线程池中断
                print(f"任务 {args} 发生未知异常 [{type(e).__name__}]: {e}")
    print(f"全部完成, 用时: {time.time() - start_time:.2f}s\n")
    return results


def run_process_pool_tasks(
    tasks: List[Tuple],
    fn: Callable[..., Any],
    max_workers: int = 5,
    desc: Optional[str] = None,
) -> List[Dict]:
    """
    多进程并发调度执行任务，各任务(参数tuple)交由fn, 自动捕获异常与输出，返回所有成功结果。适用于 CPU 密集型任务。

    Args:
        tasks: List[Tuple]，每个元素是fn的参数元组
        fn: 任务处理函数, 需兼容 *args 方式
        max_workers: 最大并发进程数
        desc: 用于打印的任务描述
    Returns:
        results: List[Dict|Any]，函数返回的结果列表
    """
    if desc:
        print(f"【进程池任务】{desc} ...")
    start_time = time.time()
    results = []
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        future_to_task = {executor.submit(fn, *args): args for args in tasks}
        for future in as_completed(future_to_task):
            args = future_to_task[future]
            try:
                res = future.result()
                results.append(res)
            except (ValueError, TypeError, RuntimeError, OSError) as e:
                print(f"任务 {args} 发生异常 [{type(e).__name__}]: {e}")
            except Exception as e:  # pylint: disable=broad-except
                # 捕获其他未知异常，避免进程池中断
                print(f"任务 {args} 发生未知异常 [{type(e).__name__}]: {e}")
    print(f"全部完成, 用时: {time.time() - start_time:.2f}s\n")
    return results


# For example:
# def work(start, end, tid):
#     print(tid, start, end)
# calculate_thread_tasks(53, 4)
# run_thread_pool_tasks([(1,10,1),(11,20,2)], work, max_workers=2)
