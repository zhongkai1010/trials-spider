"""CHICTR 数据抓取程序

提供中国临床试验注册中心（CHICTR）网站的数据抓取功能，
支持多线程并发抓取、表格数据提取、数据库存储等功能。
"""

import logging
from concurrent.futures import (
    CancelledError,
    FIRST_COMPLETED,
    ThreadPoolExecutor,
    wait,
)
from typing import List, Tuple

from task import process_pages_range


def run(
    logger: logging.Logger,
    thread_args: List[Tuple],
    max_workers: int,
) -> List[dict]:
    """
    运行抓取任务

    使用多线程并发抓取数据，并支持 Ctrl+C 优雅中断。

    执行流程：
    1. 创建线程池并提交任务
    2. 等待所有线程完成
    3. 处理中断信号（如收到 Ctrl+C）

    Args:
        logger: 日志对象
        thread_args: 线程参数列表，每个元素为 (start_page, end_page, thread_id, database_path_str, base_url, scraper_config, pages_pbar, logger)
        max_workers: 最大工作线程数

    Returns:
        list: 任务执行结果列表
    """
    # 步骤1: 创建线程池并提交任务
    logger.info("步骤1开始: 创建线程池并提交任务...")
    results = []
    try:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = []
            for task_args in thread_args:
                future = executor.submit(process_pages_range, *task_args)
                futures.append(future)
            logger.info("步骤1完成: 线程池创建完成，已提交 %d 个任务", len(futures))

            # 步骤2: 等待所有线程完成，使用 wait 配合超时可以更快响应中断
            logger.info("步骤2开始: 等待所有线程完成...")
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
                        except CancelledError as e:
                            logger.warning(f"线程任务被取消: {e}")
                        except (ValueError, OSError, RuntimeError) as e:
                            # 明确的异常类型：值错误、系统错误、运行时错误
                            logger.error(f"线程执行异常: {e}", exc_info=True)
                        except Exception as e:
                            # 其他未知异常
                            logger.error(f"线程执行发生未知异常: {e}", exc_info=True)
                        remaining_futures.remove(future)
                logger.info("步骤2完成: 所有线程正常完成")
            except KeyboardInterrupt:
                # 步骤3: 处理中断信号（收到 Ctrl+C）
                logger.warning("\n" + "=" * 60)
                logger.warning("步骤3开始: 收到中断信号（Ctrl+C）")
                logger.warning(f"当前剩余线程数: {len(remaining_futures)}")

                # 步骤3.1: 取消所有未完成的任务
                logger.warning("步骤3.1: 取消所有未完成的 future")
                for i, future in enumerate(remaining_futures, 1):
                    cancelled = future.cancel()
                    logger.warning(f"future {i} 已取消: {'是' if cancelled else '否'}")

                # 步骤3.2: 检索已完成任务的结果
                logger.warning("步骤3.2: 检索已完成任务的结果")
                for future in futures:
                    if future.done():
                        try:
                            result = future.result()
                            if result not in results:
                                results.append(result)
                        except CancelledError as e:
                            logger.warning(f"获取已取消任务结果时异常: {e}")
                        except (ValueError, OSError, RuntimeError) as e:
                            logger.warning(f"获取任务结果时异常: {e}")
                        except Exception as e:
                            logger.warning(f"获取任务结果时发生未知异常: {e}")

                logger.warning("步骤3完成: 所有线程已终止")
                logger.warning("=" * 60)
                raise
    except KeyboardInterrupt:
        # 将中断信号继续向上抛出，让 main.py 统一处理并退出程序
        raise
    except Exception as e:
        logger.error(f"多线程任务执行过程中发生未预期异常: {e}", exc_info=True)
        raise

    return results
