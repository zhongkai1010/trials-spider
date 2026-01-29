import sys
from pathlib import Path
from common.config import load_config_file_to_dict

from common.log import setup_logger_from_config


def worker_main(config_path: Path, name: str, desc: str = "", encoding: str = "utf-8") -> None:
    # 步骤1: 加载配置文件
    try:
        config = load_config_file_to_dict(config_path, encoding)
    except FileNotFoundError as exc:
        print(f"{desc}，错误: 配置文件不存在 - {exc}")
        sys.exit(1)
    except Exception as exc:
        print(f"{desc}，错误: 配置文件加载失败 - {exc}")
        sys.exit(1)

    # 步骤2: 初始化日志系统
    config = config[name]

    # 从 worker 配置节点读取 log_filename（如果存在）
    worker_log_filename = config.get("log_filename", f"{name}_log.log")
    if worker_log_filename:
        worker_log_filename = worker_log_filename.strip()
        if not worker_log_filename:
            worker_log_filename = None

    # logger = setup_logger_from_config(config, app_name, log_filename_override=worker_log_filename)

    print("worker_log_filename: ", worker_log_filename)
