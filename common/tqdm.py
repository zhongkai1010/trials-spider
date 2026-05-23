import asyncio
import os
import sys
import threading
from typing import Any, Optional, TextIO

from tqdm import tqdm

_null_stream: Optional[TextIO] = None


def _default_tqdm_file() -> Any:
    """返回 tqdm 可用的文本输出；无控制台（如 pythonw）时 ``stderr``/``stdout`` 可能为 ``None``。"""
    global _null_stream
    err = getattr(sys, "stderr", None)
    if err is not None and getattr(err, "write", None) is not None:
        return err
    out = getattr(sys, "stdout", None)
    if out is not None and getattr(out, "write", None) is not None:
        return out
    if _null_stream is None:
        _null_stream = open(os.devnull, "w", encoding="utf-8")
    return _null_stream


def create_tqdm(
    total: int,
    desc: str,
    unit: str,
    ncols: int = 200,
    leave: bool = False,
    position: int = 0,
    **kwargs: Any,
) -> tqdm:
    """创建 tqdm 进度条。

    Args:
        total: 总迭代次数（进度条总长度）。
        desc: 进度条左侧描述文字。
        unit: 单位名称（如 "页"、"个"）。
        ncols: 进度条显示宽度（字符数），默认 140。
        leave: 完成后是否保留进度条，默认 False（避免重复行）。
        position: 多进度条时的垂直位置，默认 0。
        **kwargs: 其他传递给 tqdm 的参数（如 miniters、mininterval 等）。

    Returns:
        配置好的 tqdm 进度条实例。
    """
    if "file" not in kwargs:
        kwargs["file"] = _default_tqdm_file()

    pbar = tqdm(
        total=total,
        desc=desc,
        unit=unit,
        ncols=ncols,
        leave=leave,
        position=position,
        **kwargs,
    )
    return pbar


async def update_progress_async(
    pbar: Optional[Any],
    lock: Optional[asyncio.Lock],
    n: int = 1,
) -> None:
    """异步环境下更新共享进度条。

    Args:
        pbar: tqdm 进度条实例，为 None 时不更新。
        lock: 可选异步锁，非空时在锁内更新进度。
        n: 本次更新的步进数，默认 1。
    """
    if pbar is None:
        return
    if lock is not None:
        async with lock:
            pbar.update(n)
    else:
        pbar.update(n)


def make_progress_cb_threadsafe(pbar: Optional[Any]) -> Any:
    """创建线程安全的 progress_cb(n) 回调，用于多线程共享一个 tqdm。

    Args:
        pbar: tqdm 进度条实例，为 None 时回调不做任何事。

    Returns:
        Callable[[int], None]: progress_cb
    """
    lock = threading.Lock()

    def progress_cb(n: int = 1) -> None:
        if pbar is None or n <= 0:
            return
        with lock:
            pbar.update(n)

    return progress_cb
