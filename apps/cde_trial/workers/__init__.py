"""CDE Workers 包

提供所有 workers 的统一导入接口。
目录按子目录前缀编号（1_scraper … 13_compare），
与 `apps.cde_trial.main` 中 `main()` 的执行顺序在 compare/parser 段不完全一致：
compare 仍先于 parser 运行，逻辑名与 `from workers.<name> import run` 路径不变。

子目录前缀（编号）：
1. scraper（数据抓取）
2. update（滚动更新）
3. erratum（勘误 / 错误处理，占位）
4. parser（数据解析）
5. institution（机构数据提取）
6. investigator（研究者数据提取）
7. sponsor（申办方数据提取）
8. drug（试验药物提取）
9. ethics（伦理委员会信息提取）
10. statistics（统计指标计算）
11. archive（数据归档）
12. unregister（注销记录检测）
13. compare（数据比较）
"""

import sys
from importlib import import_module
from pathlib import Path

# Worker 名称映射：旧名称 -> 子目录名（按前缀编号）
_WORKER_MAP = {
    "scraper": "1_scraper",
    "update": "2_update",
    "erratum": "3_erratum",
    "parser": "4_parser",
    "institution": "5_institution",
    "investigator": "6_investigator",
    "sponsor": "7_sponsor",
    "drug": "8_drug",
    "ethics": "9_ethics",
    "statistics": "10_statistics",
    "archive": "11_archive",
    "unregister": "12_unregister",
    "compare": "13_compare",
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


# 按执行顺序导入所有 workers（与 main() 中 run 调用顺序一致）
# 1. scraper（数据抓取）
scraper, scraper_run = _import_worker("scraper", "1_scraper")

# 2. update（滚动更新）
update, update_run = _import_worker("update", "2_update")

# 3. erratum（勘误 / 错误处理，占位）
erratum, erratum_run = _import_worker("erratum", "3_erratum")

# 4. compare（数据比较；子目录为 13_compare）
compare, compare_run = _import_worker("compare", "13_compare")

# 5. parser（数据解析）
parser, parser_run = _import_worker("parser", "4_parser")

# 6. institution（机构数据提取）
institution, institution_run = _import_worker("institution", "5_institution")

# 7. investigator（研究者数据提取）
investigator, investigator_run = _import_worker("investigator", "6_investigator")

# 8. sponsor（申办方数据提取）
sponsor, sponsor_run = _import_worker("sponsor", "7_sponsor")

# 9. drug（试验药物提取）
drug, drug_run = _import_worker("drug", "8_drug")

# 10. ethics（伦理委员会信息提取）
ethics, ethics_run = _import_worker("ethics", "9_ethics")

# 11. statistics（统计指标计算）
statistics, statistics_run = _import_worker("statistics", "10_statistics")

# 12. archive（数据归档）
archive, archive_run = _import_worker("archive", "11_archive")

# 13. unregister（注销记录检测）
unregister, unregister_run = _import_worker("unregister", "12_unregister")

__all__ = [
    "scraper",
    "update",
    "erratum",
    "compare",
    "parser",
    "institution",
    "investigator",
    "sponsor",
    "drug",
    "ethics",
    "statistics",
    "archive",
    "unregister",
    "scraper_run",
    "update_run",
    "erratum_run",
    "compare_run",
    "parser_run",
    "institution_run",
    "investigator_run",
    "sponsor_run",
    "drug_run",
    "ethics_run",
    "statistics_run",
    "archive_run",
    "unregister_run",
]
