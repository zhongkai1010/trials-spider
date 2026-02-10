"""数据分类 run 模块。

职责：
将 trials_institution_names 中的记录按 category 分发到 4 张拆分表：
  - trials_institution_cn_pure_names
  - trials_institution_cn_eng_mixed_names
  - trials_institution_eng_pure_names
  - trials_institution_none_lang_names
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
    """数据分类主流程。"""

    # TODO: 实现具体逻辑
    logger.info("数据分类 - 暂未实现")

    return {
        "ok": True,
        "total": 0,
        "processed": 0,
        "skipped": 0,
        "error": 0,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """数据分类 run 入口，供 worker_main_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
