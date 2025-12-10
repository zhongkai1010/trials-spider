import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from typing import Dict, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from tqdm import tqdm as TqdmType

from task import execute_task
from utils.log import (
    format_thread_assignment,
    format_thread_wait_start,
    format_thread_execution_error,
)


def run(
    max_workers: int,
    max_page: int,
    scraper_config: Dict,
    logger: logging.Logger,
    pages_pbar: Optional["TqdmType"] = None,
    pbar_lock: Optional[threading.Lock] = None,
) -> None:
    """
    运行多线程任务，并支持 Ctrl+C 优雅中断。

    通过 max_page 和 max_workers 计算每个线程的起始和结束范围，
    将 [start_index, end_index] 传入 execute_task。

    Args:
        max_workers: 最大工作线程数
        max_page: 需要处理的总数量（例如总页面数）
        scraper_config: 抓取任务配置字典
        logger: 日志对象
        pages_pbar: tqdm 进度条对象（可选）
        pbar_lock: 进度条更新锁（可选，用于多线程安全更新）
    """
    # 创建共享的中断事件
    shutdown_event = threading.Event()

    try:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = []

            # TODO-08: 线程分配逻辑优化 - 参考 ctr_scraper/utils/thread.py 的 split_page_range() 函数
            #       提取为独立函数，提高可读性和可测试性
            # 计算每个线程的起始和结束范围
            if max_page <= 0 or max_workers <= 0:
                logger.warning("max_page 或 max_workers 配置不合法，跳过执行")
                return

            base = max_page // max_workers
            remainder = max_page % max_workers

            current_start = 1
            for worker_id in range(1, max_workers + 1):
                # 为前 remainder 个线程多分配 1 个
                count = base + (1 if worker_id <= remainder else 0)
                if count <= 0:
                    logger.info("线程 %s 未分配任务，跳过", worker_id)
                    continue

                start_index = current_start
                end_index = start_index + count - 1
                if start_index > max_page:
                    logger.info("线程 %s 起始位置超过 max_page，跳过", worker_id)
                    break
                if end_index > max_page:
                    end_index = max_page
                    count = end_index - start_index + 1

                logger.info(
                    format_thread_assignment(worker_id, start_index, end_index, count)
                )

                future = executor.submit(
                    execute_task,
                    worker_id=worker_id,
                    start_index=start_index,
                    end_index=end_index,
                    scraper_config=scraper_config,
                    shutdown_event=shutdown_event,
                    logger=logger,
                    pages_pbar=pages_pbar,
                    pbar_lock=pbar_lock,
                )
                futures.append(future)

                current_start = end_index + 1
                if current_start > max_page:
                    break

            # 等待所有线程完成，使用 wait 配合超时可以更快响应中断
            try:
                remaining_futures = set(futures)
                logger.info(format_thread_wait_start(len(remaining_futures)))
                while remaining_futures:
                    done, not_done = wait(
                        remaining_futures, timeout=0.1, return_when=FIRST_COMPLETED
                    )
                    for future in done:
                        try:
                            logger.debug(
                                f"等待线程完成，剩余: {len(remaining_futures)}"
                            )
                            future.result()
                            logger.debug(
                                f"线程已完成，剩余: {len(remaining_futures) - 1}"
                            )
                        except Exception as e:
                            # TODO-09: 错误处理优化 - 区分不同类型的异常，提供更详细的错误信息
                            logger.error(
                                format_thread_execution_error(
                                    e, len(remaining_futures) - 1
                                )
                            )
                        remaining_futures.remove(future)
                logger.info("所有线程正常完成")
            except KeyboardInterrupt:
                # 收到 Ctrl+C，设置中断事件，通知所有线程退出
                logger.warning("\n" + "=" * 60)
                logger.warning("收到中断信号（Ctrl+C）")
                logger.warning(f"当前剩余线程数: {len(remaining_futures)}")
                logger.warning("步骤1: 设置 shutdown_event 通知所有线程退出")
                shutdown_event.set()
                logger.warning("shutdown_event 已设置")

                # 步骤2: 再等待一小段时间，让线程有机会自行退出
                logger.warning("步骤2: 等待所有线程完成（超时2秒）")
                done, not_done = wait(remaining_futures, timeout=2.0)
                logger.warning(
                    "等待完成，已完成: %s, 未完成: %s",
                    len(done),
                    len(not_done),
                )

                # 步骤3: 取消仍未完成的任务，不再阻塞等待
                logger.warning("步骤3: 取消所有未完成的 future，不再阻塞等待线程结束")
                for i, future in enumerate(not_done, 1):
                    cancelled = future.cancel()
                    logger.warning(
                        "future %s 已取消: %s", i, "是" if cancelled else "否"
                    )

                logger.warning("步骤4: 所有线程已发出终止指令，主线程即将退出")
                logger.warning("=" * 60)
                # 直接强制退出整个进程，避免被底层浏览器线程/驱动卡住
                os._exit(1)
    except KeyboardInterrupt:
        # 将中断信号继续向上抛出，让 main.py 统一处理并退出程序
        raise
