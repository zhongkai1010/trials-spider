"""
运行模块

负责多进程任务调度和执行。
"""

import logging
import threading
from multiprocessing import Manager
from typing import List, Tuple, TYPE_CHECKING
from concurrent.futures import ProcessPoolExecutor, as_completed

from task import process_files_range
from utils.process import progress_updater
from utils.constants import (
    TASK_ARGS_COUNT,
    PROGRESS_THREAD_JOIN_TIMEOUT,
    PROGRESS_THREAD_JOIN_TIMEOUT_SHORT,
)

if TYPE_CHECKING:
    from tqdm import tqdm as TqdmType


def run(
    logger: logging.Logger,
    max_workers: int,
    task_args: List[Tuple],
    pbar: "TqdmType",
) -> None:
    """
    运行多进程解析任务

    此函数负责：
    1. 使用进程池并发执行文件解析任务
    2. 处理异常和中断信号
    3. 确保进度条正确关闭

    Args:
        logger: 日志对象
        max_workers: 最大并发进程数
        task_args: 任务参数列表，每个元素是一个元组，包含：
            - file_list: 文件路径列表
            - start_index: 起始索引
            - end_index: 结束索引
            - process_id: 进程ID
            - database_path: 数据库路径
            - delete_source_file: 是否删除源文件
            - save_dir: 保存目录
            - use_wal_mode: 是否启用WAL模式
        pbar: tqdm 进度条对象
    """
    logger.info(
        "开始执行多进程任务，进程数 = %d，任务数 = %d", max_workers, len(task_args)
    )

    # 创建 Manager 和进度队列，用于子进程向主进程发送进度更新信号
    # 使用 Manager().Queue() 而不是 Queue()，因为 Windows 上 Queue 不能直接传递给子进程
    manager = Manager()
    progress_queue = manager.Queue()

    # 从 pbar 中获取总文件数（用于进度更新线程）
    total_files = (
        pbar.total
        if hasattr(pbar, "total")
        else (len(task_args[0][0]) if task_args else 0)
    )

    # 创建并启动进度更新线程
    progress_thread = threading.Thread(
        target=progress_updater, args=(pbar, progress_queue, total_files), daemon=True
    )
    progress_thread.start()

    # 将进度队列添加到每个任务参数中
    task_args_with_queue = [args + (progress_queue,) for args in task_args]

    executor = None
    results = []
    try:
        # 使用进程池并发执行任务
        executor = ProcessPoolExecutor(max_workers=max_workers)
        future_to_task = {}
        for args in task_args_with_queue:
            # 确保 args 包含所有必需的参数（TASK_ARGS_COUNT + 1，因为包含 progress_queue）
            expected_count = TASK_ARGS_COUNT + 1
            if len(args) == expected_count:
                # 显式展开参数，确保类型检查器能正确识别
                (
                    file_list,
                    start_index,
                    end_index,
                    process_id,
                    database_path,
                    delete_source_file,
                    save_dir,
                    use_wal_mode,
                    progress_queue,
                ) = args
                future = executor.submit(
                    process_files_range,
                    file_list,
                    start_index,
                    end_index,
                    process_id,
                    database_path,
                    delete_source_file,
                    save_dir,
                    use_wal_mode,
                    progress_queue,
                )
                future_to_task[future] = args
            else:
                logger.error(
                    f"任务参数数量不正确: 期望{expected_count}个，实际{len(args)}个"
                )
                raise ValueError(
                    f"任务参数数量不正确: 期望{expected_count}个，实际{len(args)}个"
                )
        for future in as_completed(future_to_task):
            try:
                res = future.result()
                results.append(res)
            except (ValueError, OSError, FileNotFoundError, PermissionError) as e:
                # 明确的异常类型：文件相关错误
                logger.error(f"处理文件时发生异常: {e}", exc_info=True)
                # 不在这里重新抛出，继续处理其他任务
            except Exception as e:
                # 其他未知异常
                logger.error(f"处理文件时发生未知异常: {e}", exc_info=True)
                # 不在这里重新抛出，继续处理其他任务

        # 发送结束信号给进度更新线程
        progress_queue.put(None)
        # 等待进度更新线程完成
        progress_thread.join(timeout=PROGRESS_THREAD_JOIN_TIMEOUT)
        logger.info("所有任务执行完成")
    except KeyboardInterrupt:
        logger.warning("收到用户中断信号（Ctrl+C），正在停止解析任务...")
        if executor:
            executor.shutdown(wait=False)
        progress_queue.put(None)
        progress_thread.join(timeout=PROGRESS_THREAD_JOIN_TIMEOUT_SHORT)
        pbar.close()
        raise SystemExit("用户中断解析任务")
    except SystemExit:
        logger.warning("解析任务被中断")
        if executor:
            executor.shutdown(wait=False)
        progress_queue.put(None)
        progress_thread.join(timeout=PROGRESS_THREAD_JOIN_TIMEOUT_SHORT)
        pbar.close()
        raise
    except Exception as e:
        logger.error(f"处理文件时发生异常: {e}", exc_info=True)
        if executor:
            executor.shutdown(wait=False)
        progress_queue.put(None)
        progress_thread.join(timeout=PROGRESS_THREAD_JOIN_TIMEOUT_SHORT)
        pbar.close()
        raise
    finally:
        # 确保 executor 被正确关闭
        if executor:
            try:
                executor.shutdown(wait=True)
            except Exception:
                pass
        # 关闭 Manager 和进度条
        try:
            manager.shutdown()
        except Exception:
            pass
        if pbar:
            pbar.close()
            logger.debug("进度条已关闭")
