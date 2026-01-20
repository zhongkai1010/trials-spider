"""CDE 重试策略：错误分类、可恢复判定、分层重试与指数退避。"""

import logging
import random
import time
from pathlib import Path
from typing import Any, Tuple

from .scrape import scrape_single_page
from .types import RetryPolicy


def classify_error(e: BaseException) -> str:
    """将异常分为 network / page_load / element / other，用于分层重试。"""
    s = str(e).lower()
    if isinstance(e, (ConnectionError, OSError)) or "net::" in s or "connection" in s:
        return "network"
    if isinstance(e, TimeoutError) or "timeout" in s:
        return "page_load"
    if "selector" in s or "locator" in s or "element" in s or "gotopage" in s:
        return "element"
    return "other"


def is_recoverable(e: BaseException) -> bool:
    """不可恢复错误不重试：KeyboardInterrupt、SystemExit 等。"""
    if isinstance(e, (KeyboardInterrupt, SystemExit)):
        return False
    return True


def scrape_single_page_with_retry(
    page: Any,
    page_num: int,
    save_dir: Path,
    logger: logging.Logger,
    policy: RetryPolicy,
) -> Tuple[bool, str]:
    """带分层重试与指数退避的单页抓取。返回 (True, filepath) 或 (False, reason)。"""
    kind = "element"
    max_for_kind = policy.element_max_retries
    attempt = 0

    while True:
        try:
            ok, msg = scrape_single_page(page, page_num, save_dir, logger)
            if ok:
                return (True, msg)
            if msg == "no_filename":
                kind, max_for_kind = "element", policy.element_max_retries
            if attempt >= max_for_kind:
                return (False, msg)
        except Exception as e:
            if not is_recoverable(e):
                raise
            kind = classify_error(e)
            max_for_kind = {
                "network": policy.network_max_retries,
                "page_load": policy.page_load_max_retries,
                "element": policy.element_max_retries,
                "other": policy.element_max_retries,
            }[kind]
            if attempt >= max_for_kind:
                return (False, str(e))
        delay = min(
            policy.base_delay_sec * (2 ** attempt),
            policy.max_delay_sec,
        ) + random.uniform(0, 0.5)
        logger.debug(
            "重试 第%d页 第%d次  %s  %.1fs 后重试",
            page_num, attempt + 1, kind, delay,
        )
        time.sleep(delay)
        attempt += 1
