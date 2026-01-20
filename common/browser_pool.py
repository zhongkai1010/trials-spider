"""浏览器实例池：固定数量浏览器，线程通过 acquire/release 共享，各自使用独立 Context/Page。"""

import logging
import queue
import threading
from typing import Any, Dict, Optional

from common.browser import create_browser


class BrowserPool:
    """浏览器实例池。线程 acquire 取浏览器，创建独立 Context 与 Page 使用，release 归还。"""

    def __init__(
        self,
        playwright: Any,
        browser_config: Dict[str, Any],
        size: int,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self._playwright = playwright
        self._config = browser_config
        self._size = max(1, size)
        self._log = logger or logging.getLogger(__name__)
        self._queue: "queue.Queue[Any]" = queue.Queue(maxsize=self._size)
        self._closed = threading.Event()

        for _ in range(self._size):
            try:
                b = create_browser(
                    self._playwright,
                    headless=browser_config.get("headless", True),
                    slow_mo=browser_config.get("slow_mo", 500),
                )
                self._queue.put(b)
            except Exception as e:
                self._log.warning("浏览器池: 创建实例失败，%s", e)

    def acquire(self, timeout: Optional[float] = None) -> Any:
        """从池中取一个浏览器，阻塞直到可用或超时。close() 后调用会返回 None。"""
        if self._closed.is_set():
            return None
        try:
            return self._queue.get(block=True, timeout=timeout)
        except queue.Empty:
            return None

    def release(self, browser: Any) -> None:
        """将浏览器归还到池；若池已关闭则直接关闭浏览器。"""
        if browser is None:
            return
        if self._closed.is_set():
            try:
                browser.close()
            except Exception:
                pass
            return
        try:
            self._queue.put_nowait(browser)
        except queue.Full:
            try:
                browser.close()
            except Exception:
                pass

    def close(self) -> None:
        """关闭池：不再接受 acquire，并关闭队列中及后续 release 的浏览器。"""
        self._closed.set()
        while True:
            try:
                b = self._queue.get_nowait()
            except queue.Empty:
                break
            try:
                b.close()
            except Exception:
                pass
