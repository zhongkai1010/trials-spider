"""机构名称清理与映射 Workers 包

提供所有 workers 的统一导入接口。
目录已按执行顺序重命名（1_cde, 2_ctr, 3_cfdi, 4_cleansing），
但通过此文件保持原有的导入路径不变。

执行顺序：
1. cde - CDE数据机构名称清理与映射
2. ctr - CTR数据机构名称清理与映射
3. cfdi - CIDF数据机构名称清理与映射
4. cleansing - 机构名称清理与映射
"""

import sys
from importlib import import_module
from pathlib import Path

# Worker 名称映射：旧名称 -> 新目录名
_WORKER_MAP = {
    "cde": "1_cde",
    "ctr": "2_ctr",
    "cfdi": "3_cfdi",
    "cn_pure_cleansing": "4_cn_pure_cleansing",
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
            # 将模块注册到 sys.modules，使用旧名称作为键，这样 from workers.cde import run 就能工作
            sys.modules[f"workers.{old_name}"] = new_module
            # 同时注册新名称，以防万一
            sys.modules[f"workers.{new_dir}"] = new_module
            return new_module, new_module.run
        except ImportError as e:
            raise ImportError(f"无法从新目录导入 worker: {old_name} ({new_dir}) - {e}") from e
    elif old_dir_path.exists():
        # 目录未重命名，从旧目录导入
        try:
            old_module = import_module(f".{old_name}", package="workers")
            return old_module, old_module.run
        except ImportError as e:
            raise ImportError(f"无法从旧目录导入 worker: {old_name} - {e}") from e
    else:
        raise ImportError(f"Worker 目录不存在: {old_name} 或 {new_dir}")


# 按执行顺序导入所有 workers
# 1. cde（CDE数据机构名称清理与映射）
cde, cde_run = _import_worker("cde", "1_cde")

# 2. ctr（CTR数据机构名称清理与映射）
ctr, ctr_run = _import_worker("ctr", "2_ctr")

# 3. cfdi（CIDF数据机构名称清理与映射）
cfdi, cfdi_run = _import_worker("cfdi", "3_cfdi")

# 4. cleansing（机构名称清理与映射）
cn_pure_cleansing, cn_pure_cleansing_run = _import_worker("cn_pure_cleansing", "4_cn_pure_cleansing")


__all__ = [
    "cde",
    "ctr",
    "cfdi",
    "cn_pure_cleansing",
    "cde_run",
    "ctr_run",
    "cfdi_run",
    "cn_pure_cleansing_run",
]
