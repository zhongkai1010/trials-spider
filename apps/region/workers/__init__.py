"""Regions Workers 包.

目录按执行顺序命名，通过此文件保持统一导入路径。

执行顺序：
1. country_code - 国家/区划代码
2. dmfw_mca - 采集区划信息（地名服务·民政）
3. xzqh_mca - 采集全国行政区划信息
4. classification - 行政区域数据归类
5. generate - 生成 address.json

每个 worker 导出其 Worker 与 Config 类（通过 importlib 加载，避免数字目录名导致的语法问题）。
"""

import sys
from importlib import import_module

_WORKER_DIRS = {
    "country_code": "1_country_code",
    "dmfw_mca": "2_dmfw_mca",
    "xzqh_mca": "3_xzqh_mca",
    "classification": "4_classification",
    "generate": "5_generate",
}

_WORKER_CLASSES = {
    "country_code": "CountryCodeWorker",
    "dmfw_mca": "DmfwMcaWorker",
    "xzqh_mca": "XzqhMcaWorker",
    "classification": "ClassificationWorker",
    "generate": "GenerateWorker",
}

_CONFIG_CLASSES = {
    "country_code": "CountryCodeConfig",
    "dmfw_mca": "DmfwMcaConfig",
    "xzqh_mca": "XzqhMcaConfig",
    "classification": "ClassificationConfig",
    "generate": "GenerateConfig",
}


def _get_worker(name: str):
    new_dir = _WORKER_DIRS[name]
    class_name = _WORKER_CLASSES[name]
    module = import_module(f".{new_dir}", package="apps.region.workers")
    sys.modules[f"apps.region.workers.{name}"] = module
    sys.modules[f"apps.region.workers.{new_dir}"] = module
    return getattr(module, class_name)


def _get_config(name: str):
    new_dir = _WORKER_DIRS[name]
    class_name = _CONFIG_CLASSES[name]
    module = import_module(f".{new_dir}", package="apps.region.workers")
    return getattr(module, class_name)


CountryCodeWorker = _get_worker("country_code")
DmfwMcaWorker = _get_worker("dmfw_mca")
XzqhMcaWorker = _get_worker("xzqh_mca")
ClassificationWorker = _get_worker("classification")
GenerateWorker = _get_worker("generate")

CountryCodeConfig = _get_config("country_code")
DmfwMcaConfig = _get_config("dmfw_mca")
XzqhMcaConfig = _get_config("xzqh_mca")
ClassificationConfig = _get_config("classification")
GenerateConfig = _get_config("generate")

__all__ = [
    "CountryCodeWorker",
    "DmfwMcaWorker",
    "XzqhMcaWorker",
    "ClassificationWorker",
    "GenerateWorker",
    "CountryCodeConfig",
    "DmfwMcaConfig",
    "XzqhMcaConfig",
    "ClassificationConfig",
    "GenerateConfig",
]
