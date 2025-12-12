"""CHICTR 页面下载程序

从数据库中读取未解析的数据，下载详情页面源码并保存到本地。
"""

import logging
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from task import process_trials_range

DownloadConfig = Dict[str, Any]
ThreadArgs = Tuple[
    int,  # start_index
    int,  # end_index
    int,  # thread_id
    str,  # database_path_str
    str,  # base_url
    Path,  # download_path
    DownloadConfig,  # download_config
    logging.Logger,  # logger
    Optional[Any],  # trials_pbar
]


def run(
    download_config: DownloadConfig,
    logger: logging.Logger,
    thread_args: List[ThreadArgs],
    max_workers: int,
    trials_pbar: Optional[Any] = None,
) -> List[dict]:
    """运行下载任务

    使用多线程并发下载数据，并支持 Ctrl+C 优雅中断。

    Args:
        download_config: 下载任务配置字典
        logger: 日志对象
        thread_args: 线程参数列表，每个元素为 (start_index, end_index, thread_id, database_path_str, base_url, download_path, download_config, logger, trials_pbar)
        max_workers: 最大工作线程数
        trials_pbar: 进度条对象（可选），用于更新下载进度

    Returns:
        list: 任务执行结果列表
    """
    # 使用线程池执行任务
    logger.info("开始执行下载任务...")
    logger.info("-" * 60)

    results: List[dict] = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = []
        for task_args in thread_args:
            future = executor.submit(process_trials_range, *task_args)
            futures.append(future)

        # 等待所有线程完成，使用 wait 配合超时可以更快响应中断
        try:
            remaining_futures = set(futures)
            while remaining_futures:
                done, not_done = wait(
                    remaining_futures, timeout=0.1, return_when=FIRST_COMPLETED
                )
                for future in done:
                    try:
                        result = future.result()
                        results.append(result)
                    except (ValueError, OSError, RuntimeError) as e:
                        logger.error("线程执行异常: %s", e)
                    except Exception as e:
                        logger.error("线程执行发生未知异常: %s", e, exc_info=True)
                    remaining_futures.remove(future)
            return results
        except KeyboardInterrupt:
            # 收到 Ctrl+C，取消所有未完成的任务
            logger.warning("\n" + "=" * 60)
            logger.warning("收到中断信号（Ctrl+C）")
            logger.warning(f"当前剩余线程数: {len(remaining_futures)}")
            logger.warning("步骤1: 取消所有未完成的 future")

            # 取消未完成的任务
            for i, future in enumerate(remaining_futures, 1):
                cancelled = future.cancel()
                logger.warning("future %d 已取消: %s", i, "是" if cancelled else "否")

            # 尝试获取已完成任务的结果
            logger.warning("步骤2: 检索已完成任务的结果")
            for future in futures:
                if future.done():
                    try:
                        result = future.result()
                        if result not in results:
                            results.append(result)
                    except (ValueError, OSError, RuntimeError) as e:
                        logger.warning("获取任务结果时异常: %s", e)
                    except Exception as e:
                        logger.warning(
                            "获取任务结果时发生未知异常: %s", e, exc_info=True
                        )

            logger.warning("步骤3: 所有线程已终止")
            logger.warning("=" * 60)
            raise
