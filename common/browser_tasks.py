from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

_BACKGROUND_TASKS: set[asyncio.Task[Any]] = set()
_BACKGROUND_TASK_LOGGER = logging.getLogger(__name__)


def track_background_task(task: asyncio.Task[Any], label: str) -> asyncio.Task[Any]:
    """登记异步后台任务并记录未捕获异常。

    Args:
        task: 由当前 event loop 创建的 ``asyncio.Task``。
        label: 任务来源说明，用于异常日志。

    Returns:
        原 task，便于调用方按需继续持有。
    """
    _BACKGROUND_TASKS.add(task)

    def _done(done_task: asyncio.Task[Any]) -> None:
        _BACKGROUND_TASKS.discard(done_task)
        try:
            # 主动读取结果，避免 asyncio 输出 task exception was never retrieved
            done_task.result()
        except asyncio.CancelledError:
            pass
        except Exception:
            _BACKGROUND_TASK_LOGGER.exception("浏览器后台任务异常: %s", label)

    # 后台任务结束时统一回收并记录异常，避免事件回调中的异常悄悄丢失
    task.add_done_callback(_done)
    return task


def create_tracked_background_task(coro: Coroutine[Any, Any, Any], label: str) -> asyncio.Task[Any]:
    """创建并登记异步后台任务。

    Args:
        coro: 需要后台执行的协程。
        label: 任务来源说明，用于异常日志。

    Returns:
        已创建并登记回收回调的 task。
    """
    # Playwright 事件回调中没有 await 入口，只能转为后台任务并登记异常回收
    task = asyncio.create_task(coro)
    return track_background_task(task, label)


