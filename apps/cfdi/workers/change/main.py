"""CFDI 机构变更比较 worker 单独运行入口

加载 config.ini、初始化日志、调用 run 执行变更比较；支持 Ctrl+C 中断。
"""

import os
import sys
from pathlib import Path
from typing import Any, Dict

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
        print(f"错误: 配置加载失败 - {exc}")
        sys.exit(1)

    task_name = config.get("change", "name", fallback="机构变更比较")
    app_name = f"{APP_NAME}-{task_name}"

    # 从 worker 配置节点读取 log_filename（如果存在）
    worker_log_filename = config.get("change", "log_filename", fallback=None)
    if worker_log_filename:
        worker_log_filename = worker_log_filename.strip()
        if not worker_log_filename:
            worker_log_filename = None

    logger = setup_logger_from_config(config, app_name, log_filename_override=worker_log_filename)

    log_worker_start(logger, app_name, config_path)

    try:
        result: Dict[str, Any] = run(logger, config, init_database=True)
        log_worker_result(logger, app_name, result)
    except KeyboardInterrupt:
        logger.warning("收到用户中断（Ctrl+C）")
        sys.stderr.write("\n程序被用户中断\n")
        os._exit(1)
    except Exception as exc:
        logger.error("执行错误: %s", exc, exc_info=True)
        sys.stderr.write(f"\n执行错误: {exc}\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
