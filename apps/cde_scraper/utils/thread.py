import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime


def worker_task(
    worker_id: int,
    max_count: int,
    shutdown_event: threading.Event,
    logger: logging.Logger,
) -> None:
    """
    工作线程任务函数。

    Args:
        worker_id: 工作线程 ID
        max_count: 最大执行次数
        shutdown_event: 关闭事件，用于通知线程退出
        logger: 日志对象
    """
    logger.info(f"[线程 {worker_id}] 开启线程")
    count = 0

    while count < max_count:
        # 检查中断信号
        if shutdown_event.is_set():
            logger.info(
                f"[线程 {worker_id}] 检测到 shutdown_event 已设置，正在退出循环"
            )
            break

        now = datetime.now()
        logger.info(
            f"线程 {worker_id} - 第 {count + 1} 次 - 日期: {now.strftime('%Y-%m-%d %H:%M:%S')}"
        )
        count += 1

        # 分段睡眠，可以更快响应中断信号
        # 将 1 秒分成 10 段，每段 0.1 秒
        for _ in range(10):
            if shutdown_event.is_set():
                logger.info(
                    f"[线程 {worker_id}] 在睡眠中检测到 shutdown_event，退出睡眠"
                )
                break
            time.sleep(0.1)

    logger.info(f"[线程 {worker_id}] 结束线程，共执行 {count} 次")


def run_with_thread_pool(max_workers: int, max_count: int, logger: logging.Logger):
    """
    使用线程池执行任务，并支持 Ctrl+C 优雅中断。

    Args:
        max_workers: 最大工作线程数
        max_count: 每个线程执行的最大次数
        logger: 日志对象
    """
    # 创建共享的中断事件
    shutdown_event = threading.Event()

    try:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # 根据 max_workers 开启多个线程
            futures = []
            for i in range(1, max_workers + 1):
                future = executor.submit(
                    worker_task,
                    worker_id=i,
                    max_count=max_count,
                    shutdown_event=shutdown_event,
                    logger=logger,
                )
                futures.append(future)

            # 等待所有线程完成，使用 wait 配合超时可以更快响应中断
            try:
                remaining_futures = set(futures)
                logger.info(
                    f"开始等待所有线程完成，剩余线程数: {len(remaining_futures)}"
                )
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
                            logger.error(
                                f"线程执行异常: {e}, 剩余: {len(remaining_futures) - 1}"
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

                # 等待所有线程完成
                logger.warning("步骤2: 等待所有线程完成（超时2秒）")
                done, not_done = wait(remaining_futures, timeout=2.0)
                logger.warning(
                    f"等待完成，已完成: {len(done)}, 未完成: {len(not_done)}"
                )

                logger.warning("步骤3: 检索所有 future 的结果和异常")
                for i, future in enumerate(remaining_futures, 1):
                    try:
                        logger.debug(f"检索 future {i}/{len(remaining_futures)}")
                        future.result()
                        logger.debug(f"future {i} 完成")
                    except Exception as e:
                        logger.warning(f"future {i} 异常: {e}")

                logger.warning("步骤4: 所有线程已终止")
                logger.warning("=" * 60)
                raise
    except KeyboardInterrupt:
        # 最外层再捕获一次，避免异常向上传播
        pass
