import logging
import threading
import time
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
