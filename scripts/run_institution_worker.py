"""
单独执行 institution 的某个 worker：cde | cidf | ctr | cn_name

用法: python run_institution_worker.py <cde|cidf|ctr|cn_name>
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
INSTITUTION_ROOT = PROJECT_ROOT / "apps" / "institution"
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(INSTITUTION_ROOT))

from utils.config import build_config, load_config
from common.log import setup_logger_from_config

APP_NAME = "临床试验机构名称清理与映射"


def main() -> None:
    if len(sys.argv) < 2:
        print("用法: python run_institution_worker.py <cde|cidf|ctr|cn_name>", file=sys.stderr)
        sys.exit(1)
    name = sys.argv[1].strip().lower()
    if name not in ("cde", "cidf", "ctr", "cn_name"):
        print("worker 必须是: cde, cidf, ctr, cn_name", file=sys.stderr)
        sys.exit(1)

    config_path = INSTITUTION_ROOT / "config.ini"
    if not config_path.exists():
        print(f"错误: 配置文件不存在 - {config_path}", file=sys.stderr)
        sys.exit(1)

    app_config = load_config(config_path)
    config_dict = build_config(app_config, config_path)
    database_config = config_dict["database"]
    process_config = config_dict["process"]
    database_path = database_config["database_path"]
    use_wal_mode = database_config["use_wal_mode"]
    max_workers = process_config["max_workers"]

    logger = setup_logger_from_config(app_config, f"{APP_NAME}-{name}")
    logger.info("单独执行 worker: %s, 数据库=%s, WAL=%s, max_workers=%d",
                name, database_path, use_wal_mode, max_workers)

    if name == "cde":
        from workers.cde import worker_cde
        worker_cde(logger, database_path, use_wal_mode, max_workers)
    elif name == "cidf":
        from workers.cidf import worker_cidf
        worker_cidf(logger, database_path, use_wal_mode, max_workers)
    elif name == "ctr":
        from workers.ctr import worker_ctr
        worker_ctr(logger, database_path, use_wal_mode, max_workers)
    elif name == "cn_name":
        from workers.cn_name import worker_cn_name
        worker_cn_name(logger, database_path, use_wal_mode, max_workers)

    logger.info("worker %s 执行结束", name)


if __name__ == "__main__":
    main()
