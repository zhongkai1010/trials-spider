"""CDE Workers 包

提供所有 workers 的统一导入接口。
目录已按执行顺序重命名（1_scraper, 2_update, 3_erratum 等），
但通过此文件保持原有的导入路径不变。

执行顺序：
1. scraper（数据抓取）
2. update（滚动更新）
3. erratum（勘误 / 错误处理，占位）
4 compare（数据比较）
5 parser（数据解析）
6. institution（机构数据提取）
7. investigator（研究者数据提取）
8. sponsor（申办方数据提取）
9. archive（数据归档）
10. unregister（注销记录检测）
"""

import sys
from importlib import import_module
from pathlib import Path

# Worker 名称映射：旧名称 -> 新目录名（按执行顺序）
_WORKER_MAP = {
    "scraper": "1_scraper",
    "update": "2_update",
    "erratum": "3_erratum",
    "compare": "4_compare",
    "parser": "5_parser",
    "institution": "6_institution",
    "investigator": "7_investigator",
    "sponsor": "8_sponsor",
    "archive": "9_archive",
    "unregister": "10_unregister",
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

# 2. update（滚动更新）
update, update_run = _import_worker("update", "2_update")

# 3. erratum（勘误 / 错误处理，占位）
erratum, erratum_run = _import_worker("erratum", "3_erratum")

# 4. compare（数据比较）
compare, compare_run = _import_worker("compare", "4_compare")

# 5. parser（数据解析）
parser, parser_run = _import_worker("parser", "5_parser")

# 6. institution（机构数据提取）
institution, institution_run = _import_worker("institution", "6_institution")

# 7. investigator（研究者数据提取）
investigator, investigator_run = _import_worker("investigator", "7_investigator")

# 8. sponsor（申办方数据提取）
sponsor, sponsor_run = _import_worker("sponsor", "8_sponsor")

# 9. archive（数据归档）
archive, archive_run = _import_worker("archive", "9_archive")

# 10. unregister（注销记录检测）
unregister, unregister_run = _import_worker("unregister", "10_unregister")

__all__ = [
    "scraper",
    "update",
    "erratum",
    "parser",
    "institution",
    "investigator",
    "sponsor",
    "archive",
    "compare",
    "unregister",
    "scraper_run",
    "update_run",
    "erratum_run",
    "parser_run",
    "institution_run",
    "investigator_run",
    "sponsor_run",
    "archive_run",
    "compare_run",
    "unregister_run",
]
