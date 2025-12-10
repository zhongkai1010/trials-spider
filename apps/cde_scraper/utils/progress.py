"""进度条更新工具模块

提供线程安全的进度条更新函数。
"""

import threading
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from tqdm import tqdm as TqdmType


def update_progress_bar(
    pages_pbar: Optional["TqdmType"],
    pbar_lock: Optional[threading.Lock],
    increment: int = 1,
) -> None:
    """
    线程安全地更新进度条。

    如果提供了锁，则使用锁保护更新操作；否则直接更新。
    如果进度条为 None，则不执行任何操作。

    Args:
        pages_pbar: tqdm 进度条对象（可选）
        pbar_lock: 进度条更新锁（可选，用于多线程安全更新）
        increment: 进度条增量，默认为 1
    """
    if pages_pbar is None:
        return

    if pbar_lock is not None:
        with pbar_lock:
            pages_pbar.update(increment)
    else:
        pages_pbar.update(increment)
