"""ChiCTR Workers 包。

提供所有 workers 的统一导入接口。
目录按执行顺序命名（1_scraper, 2_download, 3_parser 等），
通过此文件保持逻辑名称导入路径不变。

执行顺序：
1. scraper（列表抓取，写入 ctr_trials）
2. download（详情页下载）
3. parser（详情页解析，写入 ctr_trials_details）
4. archive（文件归档）
5. institution（机构信息解析）
6. investigator（研究者信息解析）
7. change_scraper（历史版本列表解析，写入 ctr_trials_changes）
8. change_download（历史版本详情页下载）
9. change_parser（历史版本详情页解析，更新 ctr_trials_changes）
10. status_check（试验状态检查）
"""

import sys
from importlib import import_module
from pathlib import Path
from types import ModuleType
from typing import Callable, Tuple


def _import_worker(old_name: str, new_dir: str) -> Tuple[ModuleType, Callable]:
    """导入 worker 模块，支持新旧目录名，并注册到 sys.modules。

    Args:
        old_name: 逻辑名称，例如 scraper、download 等。
        new_dir: 物理目录名称，例如 1_scraper、2_download 等。

    Returns:
        (模块对象, 该模块中的 run 函数) 元组。
    """
    workers_dir = Path(__file__).parent

    new_dir_path = workers_dir / new_dir
    old_dir_path = workers_dir / old_name

    if new_dir_path.exists():
        try:
            new_module = import_module(f".{new_dir}", package="workers")
        except ImportError as e:
            raise ImportError(f"无法从新目录导入 worker: {old_name} ({new_dir}) - {e}") from e

        sys.modules[f"workers.{old_name}"] = new_module
        sys.modules[f"workers.{new_dir}"] = new_module
        return new_module, getattr(new_module, "run")

    if old_dir_path.exists():
        try:
            old_module = import_module(f".{old_name}", package="workers")
        except ImportError as e:
            raise ImportError(f"无法从旧目录导入 worker: {old_name} - {e}") from e

        return old_module, getattr(old_module, "run")

    raise ImportError(f"Worker 目录不存在: {old_name} 或 {new_dir}")


# 1. scraper（列表抓取）
scraper, scraper_run = _import_worker("scraper", "1_scraper")

# 2. download（详情页下载）
download, download_run = _import_worker("download", "2_download")

# 3. parser（详情页解析）
parser, parser_run = _import_worker("parser", "3_parser")

# 4. archive（文件归档）
archive, archive_run = _import_worker("archive", "4_archive")

# 5. institution（机构信息解析）
institution, institution_run = _import_worker("institution", "5_institution")

# 6. investigator（研究者信息解析）
investigator, investigator_run = _import_worker("investigator", "6_investigator")

# 7. change_scraper（历史版本列表解析）
change_scraper, change_scraper_run = _import_worker("change_scraper", "7_change_scraper")

# 8. change_download（历史版本详情页下载）
change_download, change_download_run = _import_worker("change_download", "8_change_download")

# 9. change_parser（历史版本详情页解析）
change_parser, change_parser_run = _import_worker("change_parser", "9_change_parser")

# 10. status_check（试验状态检查）
status_check, status_check_run = _import_worker("status_check", "10_status_check")

__all__ = [
    "scraper",
    "download",
    "parser",
    "archive",
    "institution",
    "investigator",
    "change_scraper",
    "change_download",
    "change_parser",
    "status_check",
    "scraper_run",
    "download_run",
    "parser_run",
    "archive_run",
    "institution_run",
    "investigator_run",
    "change_scraper_run",
    "change_download_run",
    "change_parser_run",
    "status_check_run",
]

