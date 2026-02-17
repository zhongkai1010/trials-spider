"""Regions Workers 包.

目录按执行顺序命名，通过此文件保持统一导入路径。

执行顺序：
1. country_code - 国家/区划代码
2. dmfw_mca - 采集区划信息（地名服务·民政）
3. xzqh_mca - 采集全国行政区划信息
4. classification - 行政区域数据归类
5. generate - 生成 address.json
"""

import sys
from importlib import import_module
from pathlib import Path

_WORKER_MAP = {
    "country_code": "1_country_code",
    "dmfw_mca": "2_dmfw_mca",
    "xzqh_mca": "3_xzqh_mca",
    "classification": "4_classification",
    "generate": "5_generate",
}


def _import_worker(old_name: str, new_dir: str):
    """导入 worker 模块，支持目录名映射，并注册到 sys.modules."""
    workers_dir = Path(__file__).parent
    new_dir_path = workers_dir / new_dir
    old_dir_path = workers_dir / old_name

    if new_dir_path.exists():
        try:
            new_module = import_module(f".{new_dir}", package="workers")
            sys.modules[f"workers.{old_name}"] = new_module
            sys.modules[f"workers.{new_dir}"] = new_module
            return new_module, new_module.run
        except ImportError as e:
            raise ImportError(f"无法从新目录导入 worker: {old_name} ({new_dir}) - {e}") from e
    elif old_dir_path.exists():
        try:
            old_module = import_module(f".{old_name}", package="workers")
            return old_module, old_module.run
        except ImportError as e:
            raise ImportError(f"无法从旧目录导入 worker: {old_name} - {e}") from e
    else:
        raise ImportError(f"Worker 目录不存在: {old_name} 或 {new_dir}")


country_code, country_code_run = _import_worker("country_code", "1_country_code")
dmfw_mca, dmfw_mca_run = _import_worker("dmfw_mca", "2_dmfw_mca")
xzqh_mca, xzqh_mca_run = _import_worker("xzqh_mca", "3_xzqh_mca")
classification, classification_run = _import_worker("classification", "4_classification")
generate, generate_run = _import_worker("generate", "5_generate")

__all__ = [
    "country_code",
    "dmfw_mca",
    "xzqh_mca",
    "classification",
    "generate",
    "country_code_run",
    "dmfw_mca_run",
    "xzqh_mca_run",
    "classification_run",
    "generate_run",
]
