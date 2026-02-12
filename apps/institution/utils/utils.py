"""
名称处理工具模块

提供机构名称的规范化、分类等非数据库操作功能。
"""

import queue
import re
import warnings
from typing import Any, List, Optional, Tuple

with warnings.catch_warnings():
    # Python 3.14+ 下，zhconv 依赖的 pkg_resources 会触发弃用告警；不影响运行但会污染日志输出
    warnings.filterwarnings(
        "ignore",
        message=r"pkg_resources is deprecated as an API\..*",
        category=UserWarning,
    )
    import zhconv

from common.address import parse_address


def parse_address_for_site(
    address: str,
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """解析地址文本（站点名称映射专用）

    说明：
    - 预处理：去除地址中的 `-` 符号，减少噪声（如"xx-xx路xx号"）
    - 解析：复用 `utils.address.parse_address` 提取省市区

    Args:
        address: 原始地址文本

    Returns:
        Tuple[Optional[str], Optional[str], Optional[str]]: (省, 市, 区)
    """
    if not address or not address.strip():
        return None, None, None

    cleaned = address.replace("-", "")
    return parse_address(cleaned)


def progress_updater(pbar: Any, progress_queue: Any, total_count: int) -> None:
    """
    进度更新线程函数，从队列中读取进度更新信号并更新进度条

    Args:
        pbar: tqdm 进度条对象
        progress_queue: 进度队列（Manager().Queue()）
        total_count: 总记录数
    """
    processed_count = 0
    while processed_count < total_count:
        try:
            # 从队列中获取进度更新信号（阻塞等待）
            signal = progress_queue.get(timeout=1)
            if signal is None:  # 结束信号
                break
            processed_count += signal
            pbar.update(signal)
        except queue.Empty:
            # 超时或暂时没有进度更新，继续等待
            continue
        except (AttributeError, OSError, ConnectionError, KeyError):
            # 队列引用失效或 Manager 已关闭，退出线程
            # 这些异常通常发生在 Manager 关闭后尝试访问队列时
            break
        except Exception:
            # 其他异常，继续等待（避免线程崩溃）
            continue
