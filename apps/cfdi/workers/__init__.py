"""CFDI Workers 包

提供所有 workers 的统一导入接口。
目录已按执行顺序重命名（1_scraper, 2_unregister 等），
但通过此文件保持原有的导入路径不变。

执行顺序：
1. scraper（数据抓取）
2. unregister（注销记录检测）
3. download（数据下载）
4. update（数据更新）
5. erratum（文件名勘误）
6. parser（数据解析）
7. address（地址解析）
8. province（省份补全）
9. geocoder（地理编码补全）
10. investigator（研究者数据同步）
11. inspection（监督检查数据同步）
12. archive（数据归档）
13. change（机构变更比较）
14. merge（文件合并）
"""

import sys
from importlib import import_module
from pathlib import Path

# Worker 名称映射：旧名称 -> 新目录名
_WORKER_MAP = {
    "scraper": "1_scraper",
    "unregister": "2_unregister",
    "download": "3_download",
    "update": "4_update",
    "erratum": "5_erratum",
    "parser": "6_parser",
    "address": "7_address",
    "province": "8_province",
    "geocoder": "9_geocoder",
    "investigator": "10_investigator",
    "inspection": "11_inspection",
    "archive": "12_archive",
    "change": "13_change",
    "merge": "14_merge",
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

# 2. unregister（注销记录检测）
unregister, unregister_run = _import_worker("unregister", "2_unregister")

# 3. download（数据下载）
download, download_run = _import_worker("download", "3_download")

# 4. update（数据更新）
update, update_run = _import_worker("update", "4_update")

# 5. erratum（文件名勘误）
erratum, erratum_run = _import_worker("erratum", "5_erratum")

# 6. parser（数据解析）
parser, parser_run = _import_worker("parser", "6_parser")

# 7. address（地址解析）
address, address_run = _import_worker("address", "7_address")

# 8. province（省份补全）
province, province_run = _import_worker("province", "8_province")

# 9. geocoder（地理编码补全）
geocoder, geocoder_run = _import_worker("geocoder", "9_geocoder")

# 10. investigator（研究者数据同步）
investigator, investigator_run = _import_worker("investigator", "10_investigator")

# 11. inspection（监督检查数据同步）
inspection, inspection_run = _import_worker("inspection", "11_inspection")

# 12. archive（数据归档）
archive, archive_run = _import_worker("archive", "12_archive")

# 13. change（机构变更比较）
change, change_run = _import_worker("change", "13_change")

# 14. merge（文件合并）
merge, merge_run = _import_worker("merge", "14_merge")

__all__ = [
    "scraper",
    "unregister",
    "download",
    "update",
    "erratum",
    "parser",
    "address",
    "province",
    "geocoder",
    "investigator",
    "inspection",
    "archive",
    "change",
    "merge",
    "scraper_run",
    "unregister_run",
    "download_run",
    "update_run",
    "erratum_run",
    "parser_run",
    "address_run",
    "province_run",
    "geocoder_run",
    "investigator_run",
    "inspection_run",
    "archive_run",
    "change_run",
    "merge_run",
]
