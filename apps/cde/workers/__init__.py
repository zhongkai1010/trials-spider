"""CDE Workers 包

提供所有 workers 的统一导入接口。
目录已按执行顺序重命名（1_scraper, 2_update, 3_erratum 等），
但通过此文件保持原有的导入路径不变。

执行顺序：
1. scraper（数据抓取）
2. update（滚动更新）
3. erratum（勘误 / 错误处理，占位）
4. parser（数据解析）
5. institution（机构数据提取）
6. investigator（研究者数据提取）
7. sponsor（申办方数据提取）
8. archive（数据归档）
9. check（文件完整性检查）
10. compare（数据比较）
11. merge（文件合并）
12. unregister（注销记录检测）
"""

import sys
from importlib import import_module
from pathlib import Path

# Worker 名称映射：旧名称 -> 新目录名（按执行顺序）
_WORKER_MAP = {
    "scraper": "1_scraper",
    "update": "2_update",
    "erratum": "3_erratum",
    "parser": "4_parser",
    "institution": "5_institution",
    "investigator": "6_investigator",
    "sponsor": "7_sponsor",
    "archive": "8_archive",
    "check": "9_check",
    "compare": "10_compare",
    "merge": "11_merge",
    "unregister": "12_unregister",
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

# 4. parser（数据解析）
parser, parser_run = _import_worker("parser", "4_parser")

# 5. institution（机构数据提取）
institution, institution_run = _import_worker("institution", "5_institution")

# 6. investigator（研究者数据提取）
investigator, investigator_run = _import_worker("investigator", "6_investigator")

# 7. sponsor（申办方数据提取）
sponsor, sponsor_run = _import_worker("sponsor", "7_sponsor")

# 8. archive（数据归档）
archive, archive_run = _import_worker("archive", "8_archive")

# 9. check（文件完整性检查）
check, check_run = _import_worker("check", "9_check")

# 10. compare（数据比较）
compare, compare_run = _import_worker("compare", "10_compare")

# 11. merge（文件合并）
merge, merge_run = _import_worker("merge", "11_merge")

# 12. unregister（注销记录检测）
unregister, unregister_run = _import_worker("unregister", "12_unregister")

__all__ = [
    "scraper",
    "update",
    "erratum",
    "parser",
    "institution",
    "investigator",
    "sponsor",
    "archive",
    "check",
    "compare",
    "merge",
    "unregister",
    "scraper_run",
    "update_run",
    "erratum_run",
    "parser_run",
    "institution_run",
    "investigator_run",
    "sponsor_run",
    "archive_run",
    "check_run",
    "compare_run",
    "merge_run",
    "unregister_run",
]
