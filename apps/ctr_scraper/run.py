"""CHICTR 数据抓取程序

提供中国临床试验注册中心（CHICTR）网站的数据抓取功能，
支持多线程并发抓取、表格数据提取、数据库存储等功能。
"""

import logging
import os
import sys
from concurrent.futures import (
    CancelledError,
    FIRST_COMPLETED,
    ThreadPoolExecutor,
    wait,
)
from typing import List, Tuple

# 将项目根目录加入 sys.path，便于导入 common 包
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# ruff: noqa: E402

from common.log import remove_console_handlers  # type: ignore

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
    results = []
    try:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = []
            for task_args in thread_args:
                future = executor.submit(process_pages_range, *task_args)
                futures.append(future)
            logger.info("步骤1: 线程池创建并提交任务，已提交 %d 个任务", len(futures))

            # 在任务分配完成后，移除控制台处理器，避免干扰进度条显示
            remove_console_handlers(logger)

            # 步骤2: 等待所有线程完成，使用 wait 配合超时可以更快响应中断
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
                logger.info("步骤2: 所有任务执行，共 %d 个任务", len(futures))
            except KeyboardInterrupt:
                # 步骤3: 处理中断信号（收到 Ctrl+C）
                logger.warning("步骤3: 收到用户中断信号（Ctrl+C），正在停止抓取任务")
                logger.warning("当前剩余线程数: %d", len(remaining_futures))

                # 取消所有未完成的任务
                for i, future in enumerate(remaining_futures, 1):
                    cancelled = future.cancel()
                    logger.warning(
                        "future %d 已取消: %s", i, "是" if cancelled else "否"
                    )

                # 检索已完成任务的结果
                for future in futures:
                    if future.done():
                        try:
                            result = future.result()
                            if result not in results:
                                results.append(result)
                        except CancelledError as e:
                            logger.warning("获取已取消任务结果时异常: %s", e)
                        except (ValueError, OSError, RuntimeError) as e:
                            logger.warning("获取任务结果时异常: %s", e)
                        except Exception as e:
                            logger.warning("获取任务结果时发生未知异常: %s", e)

                logger.warning("步骤3: 所有线程已终止")
                raise
    except KeyboardInterrupt:
        # 将中断信号继续向上抛出，让 main.py 统一处理并退出程序
        raise
    except Exception as e:
        logger.error(f"多线程任务执行过程中发生未预期异常: {e}", exc_info=True)
        raise

    return results
