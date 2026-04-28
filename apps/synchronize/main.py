"""
数据同步至 Web

执行流程：依次调用各 worker 的 run（由 common.worker.worker_mian_run 统一执行）。
1. syn_region - 区域数据
2. syn_cfdi - CFDI
3. syn_trials - trials-spider 核心
4. syn_cde - CDE
5. syn_chictr - ChiCTR

使用方式：在 apps/synchronize 目录下执行 python main.py
"""

import os
import sys
from pathlib import Path

import path_setup

path_setup.ensure_project_paths()

from common.config import load_config  # noqa: E402, I001
from common.constants import CONFIG_MAIN_NAME, CONFIG_MAIN_SECTION  # noqa: E402, I001
from common.log import load_log_config, setup_logger_from_config  # noqa: E402, I001
from common.worker import worker_mian_run  # noqa: E402, I001

from workers import (  # noqa: E402, I001
    syn_cde_run,
    syn_cfdi_run,
    syn_chictr_run,
    syn_region_run,
    syn_trials_run,
)


def main() -> None:
    """主函数：程序入口，依次调用 worker_mian_run 执行各 worker。"""
    config_path = Path(__file__).parent / "config.ini"
    config = load_config(config_path)

    log_config = load_log_config(config)
    app_name = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback="synchronize")
    logger = setup_logger_from_config(log_config)

    logger.info("=" * 60)
    logger.info("%s 任务开始执行", app_name)
    logger.info("=" * 60)

    workers = [
        ("syn_region", syn_region_run, True),
        ("syn_cfdi", syn_cfdi_run, True),
        ("syn_trials", syn_trials_run, True),
        ("syn_cde", syn_cde_run, True),
        ("syn_chictr", syn_chictr_run, True),
    ]

    for section, run_func, add_blank_lines in workers:
        worker_mian_run(
            section=section,
            run_func=run_func,
            logger=logger,
            config=config,
            add_blank_lines=add_blank_lines,
        )

    logger.info("=" * 60)
    logger.info("%s 任务结束执行", app_name)
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n程序被用户中断\n")
        os._exit(1)
