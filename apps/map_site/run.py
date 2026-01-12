"""
运行模块

负责多进程任务调度和执行。
"""

import logging
import threading
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import Manager
from queue import Queue
from typing import Dict, List

from tqdm import tqdm

from task import process_records_range
from utils.process import progress_updater


def run(
    logger: logging.Logger,
    max_workers: int,
    name_records: List[Dict[str, str]],
    task_args: List[tuple],
    pbar: tqdm,
) -> List[Dict[str, int]]:
    """运行多进程处理任务

    使用多进程并发处理数据，并支持进度条更新。

    Args:
        logger: 日志对象
        max_workers: 最大工作进程数
        name_records: 机构名称记录列表
        task_args: 任务参数列表，每个元素为 (start_index, end_index, process_id, options)
        pbar: 进度条对象

    Returns:
        List[Dict[str, int]]: 任务执行结果列表，每个元素是各分类表的统计
    """
    logger.info("开始执行多进程处理任务...")
    logger.info("-" * 60)
    logger.info("进程数 = %d，任务数 = %d", max_workers, len(task_args))

    results: List[Dict[str, int]] = []

    # 从 pbar 中获取总记录数（用于进度更新线程）
    total_count = pbar.total if hasattr(pbar, "total") else 0

    # 创建 Manager 和进度队列（必须在进程池之前创建）
    manager = Manager()
    progress_queue: Queue[int | None] = manager.Queue()

    # 创建并启动进度更新线程
    progress_thread = threading.Thread(
        target=progress_updater, args=(pbar, progress_queue, total_count), daemon=True
    )
    progress_thread.start()

    # 使用进程池执行任务
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        # 提交所有任务
        futures = {}
        for task_arg in task_args:
            # task_arg 包含: (start_index, end_index, process_id, options)
            # 添加 name_records 和进度队列到任务参数
            future = executor.submit(
                process_records_range,
                name_records,  # name_records
                task_arg[0],  # start_index
                task_arg[1],  # end_index
                task_arg[2],  # process_id
                task_arg[3],  # options
                progress_queue,  # progress_queue
            )
            futures[future] = task_arg[2]  # process_id

        # 处理结果收集
        try:
            for future in as_completed(futures):
                try:
                    result = future.result()
                    results.append(result)
                except Exception as e:
                    process_id = futures.pop(future, "unknown")
                    logger.error(f"进程 {process_id} 执行异常: {e}", exc_info=True)

        except KeyboardInterrupt:
            logger.warning("\n" + "=" * 60)
            logger.warning("收到中断信号（Ctrl+C）")
            logger.warning("正在取消所有未完成的任务...")
            for future in futures:
                future.cancel()
            logger.warning("=" * 60)
            raise
        finally:
            # 确保所有任务完成后再发送结束信号
            # 发送结束信号给进度更新线程
            try:
                progress_queue.put(None, block=False)
            except Exception:
                pass

    # 等待进度更新线程完成（确保在关闭 Manager 前完成）
    progress_thread.join(timeout=5)

    # 关闭 Manager（这会关闭所有由它管理的对象）
    # 注意：必须在所有进程完成后才能关闭 Manager
    try:
        manager.shutdown()
    except Exception:
        pass

    return results
