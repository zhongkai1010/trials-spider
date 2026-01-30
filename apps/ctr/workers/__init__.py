"""CTR Workers 包

提供所有 workers 的统一导入接口。
目录已按执行顺序重命名（1_scraper, 2_download, 3_parser 等），
但通过此文件保持原有的导入路径不变。

执行顺序：
1. scraper（数据抓取）
2. download（数据下载）
3. parser（数据解析）
"""

import sys
from importlib import import_module
from pathlib import Path

# Worker 名称映射：旧名称 -> 新目录名（按执行顺序）
_WORKER_MAP = {
    "scraper": "1_scraper",
    "download": "2_download",
    "parser": "3_parser",
}


def _import_worker(old_name: str, new_dir: str):
    """导入 worker 模块，支持新旧目录名，并注册到 sys.modules"""
    workers_dir = Path(__file__).parent

    # 检查新目录是否存在（已重命名）
    new_dir_path = workers_dir / new_dir
    old_dir_path = workers_dir / old_name

    if new_dir_path.exists():
        # 目录已重命名，从新目录导入
        try:
            new_module = import_module(f".{new_dir}", package="workers")
            # 将模块注册到 sys.modules，使用旧名称作为键，这样 from workers.scraper import run 就能工作
            sys.modules[f"workers.{old_name}"] = new_module
            # 同时注册新名称，以防万一
            sys.modules[f"workers.{new_dir}"] = new_module
            return new_module, new_module.run
        except ImportError as e:
            raise ImportError(f"无法从新目录导入 worker: {old_name} ({new_dir}) - {e}")
    elif old_dir_path.exists():
        # 目录未重命名，从旧目录导入
        try:
            old_module = import_module(f".{old_name}", package="workers")
            return old_module, old_module.run
        except ImportError as e:
            raise ImportError(f"无法从旧目录导入 worker: {old_name} - {e}")
    else:
        raise ImportError(f"Worker 目录不存在: {old_name} 或 {new_dir}")


# 按执行顺序导入所有 workers
# 1. scraper（数据抓取）
scraper, scraper_run = _import_worker("scraper", "1_scraper")

# 2. download（数据下载）
download, download_run = _import_worker("download", "2_download")

# 3. parser（数据解析）
parser, parser_run = _import_worker("parser", "3_parser")

__all__ = [
    "scraper",
    "download",
    "parser",
    "scraper_run",
    "download_run",
    "parser_run",
]
