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
6. change（机构变更比较）
7 parser（数据解析）
8. address（地址解析）
9. province（省份补全）
10. geocoder（地理编码补全）
11. investigator（研究者数据同步）
12. inspection（监督检查数据同步）
13. archive（数据归档）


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
    "change": "6_change",
    "parser": "7_parser",
    "address": "8_address",
    "province": "9_province",
    "geocoder": "10_geocoder",
    "investigator": "11_investigator",
    "inspection": "12_inspection",
    "archive": "13_archive",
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

# 6. change（机构变更比较）
change, change_run = _import_worker("change", "6_change")

# 7. parser（数据解析）
parser, parser_run = _import_worker("parser", "7_parser")

# 8. address（地址解析）
address, address_run = _import_worker("address", "8_address")

# 9. province（省份补全）
province, province_run = _import_worker("province", "9_province")

# 10. geocoder（地理编码补全）
geocoder, geocoder_run = _import_worker("geocoder", "10_geocoder")

# 11. investigator（研究者数据同步）
investigator, investigator_run = _import_worker("investigator", "11_investigator")

# 12. inspection（监督检查数据同步）
inspection, inspection_run = _import_worker("inspection", "12_inspection")

# 13. archive（数据归档）
archive, archive_run = _import_worker("archive", "13_archive")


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
]
