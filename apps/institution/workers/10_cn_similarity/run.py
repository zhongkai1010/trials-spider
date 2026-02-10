"""中文相似度匹配 run 模块。

职责：
对纯中文机构名称进行相似度匹配与去重。
"""

import logging
from configparser import ConfigParser
from typing import Dict, Optional

from common.worker import worker_run


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, int | bool]:
    """中文相似度匹配主流程。"""

    # TODO: 实现具体逻辑
    logger.info("中文相似度匹配 - 暂未实现")

    return {
        "ok": True,
        "total": 0,
        "processed": 0,
        "matched": 0,
        "skipped": 0,
        "error": 0,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """中文相似度匹配 run 入口，供 worker_main_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
