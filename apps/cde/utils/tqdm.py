"""CDE 进度条工具模块（asyncio 兼容）。"""

import asyncio
from typing import Any, Optional


async def update_progress_async(
    pbar: Optional[Any],
    lock: Optional[asyncio.Lock],
    n: int = 1,
) -> None:
    """异步环境下更新共享进度条。"""
    if pbar is None:
        return
    if lock is not None:
        async with lock:
            pbar.update(n)
    else:
        pbar.update(n)
