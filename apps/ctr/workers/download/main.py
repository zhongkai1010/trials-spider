"""CTR 页面下载 worker 单独运行入口。"""

import os
import sys
from pathlib import Path

from common.config import load_config
from common.log import log_worker_result, log_worker_start, setup_logger_from_config
from constants import APP_NAME

from .run import run


def main() -> None:
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    try:
        config = load_config(config_path)
    except FileNotFoundError as exc:
        print(f"错误: 配置文件不存在 - {exc}")
        sys.exit(1)
    except Exception as exc:
        print(f"错误: 配置文件加载失败 - {exc}")
        sys.exit(1)

    task_name = config.get("download", "name", fallback="页面下载")
    app_name = f"{APP_NAME}-{task_name}"

    # 从 worker 配置节点读取 log_filename（如果存在）
    worker_log_filename = config.get("download", "log_filename", fallback=None)
    if worker_log_filename:
        worker_log_filename = worker_log_filename.strip()
        if not worker_log_filename:
            worker_log_filename = None

    logger = setup_logger_from_config(config, app_name, log_filename_override=worker_log_filename)
    log_worker_start(logger, app_name, config_path)

    try:
        logger.info("开始执行页面下载任务...")
        result = run(logger, config)
        log_worker_result(logger, app_name, result)
    except KeyboardInterrupt:
        logger.warning("收到用户中断信号（Ctrl+C）")
        sys.stderr.write("\n程序被用户中断\n")
        os._exit(1)
    except Exception as exc:
        logger.error("执行过程中发生错误: %s", exc, exc_info=True)
        sys.stderr.write("\n执行错误: %s\n" % exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
