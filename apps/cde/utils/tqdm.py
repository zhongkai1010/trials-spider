"""CDE 进度条工具模块"""

import threading
from typing import Any, Optional


def update_progress(
    thread_pbar: Optional[Any],
    pbar: Optional[Any],
    pbar_lock: Optional[threading.Lock],
    n: int = 1,
) -> None:
    """统一更新进度：优先用线程进度条，否则用共享 pbar+lock。"""
    if thread_pbar is not None:
        thread_pbar.update(n)
    elif pbar is not None and pbar_lock is not None:
        with pbar_lock:
            pbar.update(n)
