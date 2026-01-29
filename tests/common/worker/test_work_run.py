import logging
from pathlib import Path
from typing import Any, Dict, Optional
from common.worker import worker_run

from common.config import load_config

from common.log import LogConfig, setup_logger_from_config


def run_func(section: str, config: Dict[str, Dict[str, Any]], logger: Optional[logging.Logger]) -> Dict[str, Any]:
    if logger is None:
        logger = logging.getLogger(section)

    logger.info(f"section: {section}")
    logger.info(f"config: {config}")
    logger.info(f"logger: {logger}")

    return {"ok": True, "total": 100, "inserted": 100, "skipped": 0, "error": 0}


def test_custom_log_work_run():
    config_path = Path(__file__).resolve().parent / "config.ini"

    config = load_config(config_path)
    log_config = config.get("log", {})
    log_config = LogConfig(
        has_section=True,
        name="测试平台",
        level=log_config.get("level", "INFO"),
        console=log_config.get("console", True),
        file=log_config.get("file", True),
        log_dir=log_config.get("log_dir", ""),
        log_filename=log_config.get("log_filename", "test_work_run.log"),
    )
    logger = setup_logger_from_config(log_config)

    worker_run("scraper", run_func, config_path=config_path, logger=logger)
    worker_run("update", run_func, config_path=config_path, logger=logger)


def test_default_log_work_run():
    config_path = Path(__file__).resolve().parent / "config.ini"
    worker_run("scraper", run_func, config_path=config_path)
    worker_run("update", run_func, config_path=config_path)


if __name__ == "__main__":
    print("测试自定义日志的 worker_run")
    test_custom_log_work_run()
    print("测试自定义日志的 worker_run 结束")
    print("=" * 60)
    print("测试默认日志的 worker_run")
    test_default_log_work_run()
    print("测试默认日志的 worker_run 结束")
