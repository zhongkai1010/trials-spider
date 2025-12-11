"""CHICTR 页面下载程序

从数据库中读取未解析的数据，下载详情页面源码并保存到本地。
"""

import os
import sys
from typing import Dict, Optional, Any

# TODO #1: sys.path重复插入 - 统一在入口文件处理，或使用相对导入
# 将项目根目录加入 sys.path，便于导入 common 包
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED

from task import process_trials_range


# TODO #2: 配置字典传递过多 - 使用dataclass或TypedDict定义配置结构
def run(
    download_config: Dict,  # TODO #2: 配置字典传递过多
    logger: logging.Logger,
    thread_args: list,  # TODO #18: 类型提示不完整 - 补充完整类型提示
    max_workers: int,
    trials_pbar: Optional[Any] = None,  # TODO #18: 类型提示不完整
) -> list:  # TODO #18: 类型提示不完整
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

    results = []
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
                    except Exception as e:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
                        logger.error(f"线程执行异常: {e}")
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
                logger.warning(f"future {i} 已取消: {'是' if cancelled else '否'}")

            # 尝试获取已完成任务的结果
            logger.warning("步骤2: 检索已完成任务的结果")
            for future in futures:
                if future.done():
                    try:
                        result = future.result()
                        if result not in results:
                            results.append(result)
                    except Exception as e:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
                        logger.warning(f"获取任务结果时异常: {e}")

            logger.warning("步骤3: 所有线程已终止")
            logger.warning("=" * 60)
            raise
