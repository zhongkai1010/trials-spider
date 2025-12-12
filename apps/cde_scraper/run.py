import logging
import os
import threading
from concurrent.futures import (
    CancelledError,
    FIRST_COMPLETED,
    ThreadPoolExecutor,
    wait,
)
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from tqdm import tqdm as TqdmType

from task import execute_task
from utils.constants import ScraperConfig
from utils.log import (
    format_thread_assignment,
    format_thread_wait_start,
    format_thread_execution_error,
    remove_console_handlers,
)
from utils.thread import split_index_range


def run(
    max_workers: int,
    max_page: int,
    scraper_config: ScraperConfig,
    logger: logging.Logger,
    pages_pbar: Optional["TqdmType"] = None,
    pbar_lock: Optional[threading.Lock] = None,
) -> None:
    """
    运行多线程任务，并支持 Ctrl+C 优雅中断。

    通过 max_page 和 max_workers 计算每个线程的起始和结束范围，
    将 [start_index, end_index] 传入 execute_task。

    执行流程：
    1. 创建共享的中断事件
    2. 验证配置参数
    3. 计算并分配任务区间
    4. 移除控制台日志处理器
    5. 创建线程池并提交任务
    6. 等待所有线程完成
    7. 处理中断信号（如收到 Ctrl+C）

    Args:
        max_workers: 最大工作线程数
        max_page: 需要处理的总数量（例如总页面数）
        scraper_config: 抓取任务配置字典
        logger: 日志对象
        pages_pbar: tqdm 进度条对象（可选）
        pbar_lock: 进度条更新锁（可选，用于多线程安全更新）
    """
    # 步骤1: 创建共享的中断事件
    logger.debug("步骤1开始: 创建共享的中断事件")
    shutdown_event = threading.Event()
    logger.debug("步骤1完成: 中断事件创建成功")

    # 步骤2: 验证配置参数
    logger.debug("步骤2开始: 验证配置参数")
    if max_page <= 0 or max_workers <= 0:
        logger.warning("步骤2失败: max_page 或 max_workers 配置不合法，跳过执行")
        return
    logger.debug(
        "步骤2完成: 配置参数验证通过，max_page = %d, max_workers = %d",
        max_page,
        max_workers,
    )

    # 步骤3: 计算并分配任务区间
    logger.info("步骤3开始: 计算并分配任务区间")
    task_ranges = split_index_range(max_page, max_workers, start_index=1)
    if not task_ranges:
        logger.warning("步骤3失败: 无法分配任务区间，跳过执行")
        return
    for worker_id, start_index, end_index in task_ranges:
        count = end_index - start_index + 1
        logger.info(format_thread_assignment(worker_id, start_index, end_index, count))
    logger.info("步骤3完成: 任务区间分配完成，共 %d 个任务", len(task_ranges))

    # 步骤4: 移除控制台 handler，避免日志干扰 tqdm 进度条显示
    logger.debug("步骤4开始: 移除控制台日志处理器")
    remove_console_handlers(logger)
    logger.debug("步骤4完成: 控制台日志处理器已移除")

    # 步骤5: 创建线程池并提交任务
    logger.info("步骤5开始: 创建线程池并提交任务")
    try:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = []
            future_meta = {}

            for worker_id, start_index, end_index in task_ranges:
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
                future_meta[future] = {
                    "worker_id": worker_id,
                    "start_index": start_index,
                    "end_index": end_index,
                }
            logger.info("步骤5完成: 线程池创建完成，已提交 %d 个任务", len(futures))

            # 步骤6: 等待所有线程完成，使用 wait 配合超时可以更快响应中断
            logger.info("步骤6开始: 等待所有线程完成...")
            try:
                remaining_futures = set(futures)
                logger.info(format_thread_wait_start(len(remaining_futures)))
                while remaining_futures:
                    done, not_done = wait(
                        remaining_futures, timeout=0.1, return_when=FIRST_COMPLETED
                    )
                    for future in done:
                        meta = future_meta.get(future, {})
                        worker_id = meta.get("worker_id")
                        start_index = meta.get("start_index")
                        end_index = meta.get("end_index")
                        try:
                            logger.debug(
                                f"等待线程完成，剩余: {len(remaining_futures)}"
                            )
                            future.result()
                            logger.debug(
                                f"线程已完成，剩余: {len(remaining_futures) - 1}"
                            )
                        except CancelledError as e:
                            logger.warning(
                                format_thread_execution_error(
                                    worker_id,
                                    start_index,
                                    end_index,
                                    e,
                                    len(remaining_futures) - 1,
                                    cancelled=True,
                                )
                            )
                        except Exception as e:
                            logger.error(
                                format_thread_execution_error(
                                    worker_id,
                                    start_index,
                                    end_index,
                                    e,
                                    len(remaining_futures) - 1,
                                ),
                                exc_info=True,
                            )
                        remaining_futures.remove(future)
                logger.info("步骤6完成: 所有线程正常完成")
            except KeyboardInterrupt:
                # 步骤7: 处理中断信号（收到 Ctrl+C）
                logger.warning("\n" + "=" * 60)
                logger.warning("步骤7开始: 收到中断信号（Ctrl+C）")
                logger.warning(f"当前剩余线程数: {len(remaining_futures)}")

                # 步骤7.1: 设置 shutdown_event 通知所有线程退出
                logger.warning("步骤7.1: 设置 shutdown_event 通知所有线程退出")
                shutdown_event.set()
                logger.warning("shutdown_event 已设置")

                # 步骤7.2: 再等待一小段时间，让线程有机会自行退出
                logger.warning("步骤7.2: 等待所有线程完成（超时2秒）")
                done, not_done = wait(remaining_futures, timeout=2.0)
                logger.warning(
                    "等待完成，已完成: %s, 未完成: %s",
                    len(done),
                    len(not_done),
                )

                # 步骤7.3: 取消仍未完成的任务，不再阻塞等待
                logger.warning("步骤7.3: 取消所有未完成的 future，不再阻塞等待线程结束")
                for i, future in enumerate(not_done, 1):
                    cancelled = future.cancel()
                    logger.warning(
                        "future %s 已取消: %s", i, "是" if cancelled else "否"
                    )

                logger.warning("步骤7完成: 所有线程已发出终止指令，主线程即将退出")
                logger.warning("=" * 60)
                # 直接强制退出整个进程，避免被底层浏览器线程/驱动卡住
                os._exit(1)
    except KeyboardInterrupt:
        # 将中断信号继续向上抛出，让 main.py 统一处理并退出程序
        raise
