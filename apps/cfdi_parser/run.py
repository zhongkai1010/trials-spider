"""
CFDI 数据解析程序

从数据库中读取未分析的数据，解析 HTML 文件并更新数据库。
"""

import logging
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import Manager
from queue import Queue
from typing import List

from tqdm import tqdm

from task import process_institutions_range


def run(
    logger: logging.Logger,
    max_workers: int,
    task_args: List[tuple],
    pbar: tqdm,
) -> List[dict]:
    """运行解析任务

    使用多进程并发解析数据，并支持进度条更新。

    Args:
        logger: 日志对象
        task_args: 任务参数列表，每个元素为 (registration_numbers, start, end, thread_id, options)
        max_workers: 最大工作进程数
        pbar: 进度条对象

    Returns:
        list: 任务执行结果列表
    """
    logger.info("开始执行解析任务...")
    logger.info("-" * 60)

    results: List[dict] = []
    manager = Manager()
    progress_queue: Queue[int | None] = manager.Queue()

    # 使用进程池执行任务
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        # 提交所有任务
        futures = {}
        for task_arg in task_args:
            # task_arg 包含: (registration_numbers, start, end, thread_id, options)
            # 添加进度队列到任务参数
            future = executor.submit(
                process_institutions_range,
                task_arg[0],  # registration_numbers
                task_arg[1],  # start_index
                task_arg[2],  # end_index
                task_arg[3],  # thread_id
                task_arg[4],  # options
                progress_queue,  # progress_queue
            )
            futures[future] = task_arg[3]  # thread_id

        # 处理进度更新和结果收集
        try:
            completed_count = 0
            while completed_count < len(futures):
                # 更新进度条
                try:
                    while not progress_queue.empty():
                        progress_queue.get()
                        pbar.update(1)
                except Exception:
                    pass

                # 检查完成的任务
                for future in as_completed(futures):
                    try:
                        result = future.result()
                        results.append(result)
                        completed_count += 1
                        futures.pop(future)
                    except Exception as e:
                        thread_id = futures.pop(future, "unknown")
                        logger.error(f"进程 {thread_id} 执行异常: {e}", exc_info=True)
                        completed_count += 1

        except KeyboardInterrupt:
            logger.warning("\n" + "=" * 60)
            logger.warning("收到中断信号（Ctrl+C）")
            logger.warning("正在取消所有未完成的任务...")
            for future in futures:
                future.cancel()
            logger.warning("=" * 60)
            raise

    # 处理剩余的进度更新
    try:
        while not progress_queue.empty():
            progress_queue.get()
            pbar.update(1)
    except Exception:
        pass

    return results
