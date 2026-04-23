"""研究者 workers 包.

执行顺序：
1. standard - 标准研究者信息基础数据
2. cde - CDE数据研究者信息清理与映射
3. ctr - CTR数据研究者信息清理与映射
4. institution_name - 机构名称规范化
5. cn_eng_mixed_cleansing - 中英混合研究者名称清洗
6. cn_pure_cleansing - 纯中文研究者名称清洗
7. eng_pure_cleansing - 纯英文研究者名称清洗
8. none_lang_cleansing - 无语言研究者名称清洗
9. classify - 研究者名称分类
10. cn_match - 中文研究者名称匹配
"""

import sys
from importlib import import_module
from pathlib import Path


def _import_worker(alias: str, dir_name: str):
    """按目录名导入 worker，并注册 alias 模块路径。"""
    workers_dir = Path(__file__).parent
    dir_path = workers_dir / dir_name
    if not dir_path.exists():
        raise ImportError(f"Worker 目录不存在: {dir_name}")

    module = import_module(f".{dir_name}", package="workers")
    sys.modules[f"workers.{alias}"] = module
    sys.modules[f"workers.{dir_name}"] = module
    return module, module.run


standard, standard_run = _import_worker("standard", "1_standard")
cde, cde_run = _import_worker("cde", "2_cde")
ctr, ctr_run = _import_worker("ctr", "3_ctr")
institution_name, institution_name_run = _import_worker("institution_name", "4_institution_name")
cn_eng_mixed_cleansing, cn_eng_mixed_cleansing_run = _import_worker(
    "cn_eng_mixed_cleansing", "5_cn_eng_mixed_cleansing"
)
cn_pure_cleansing, cn_pure_cleansing_run = _import_worker("cn_pure_cleansing", "6_cn_pure_cleansing")
eng_pure_cleansing, eng_pure_cleansing_run = _import_worker("eng_pure_cleansing", "7_eng_pure_cleansing")
none_lang_cleansing, none_lang_cleansing_run = _import_worker("none_lang_cleansing", "8_none_lang_cleansing")
classify, classify_run = _import_worker("classify", "9_classify")
cn_match, cn_match_run = _import_worker("cn_match", "10_cn_match")

__all__ = [
    "standard",
    "cde",
    "ctr",
    "institution_name",
    "cn_eng_mixed_cleansing",
    "cn_pure_cleansing",
    "eng_pure_cleansing",
    "none_lang_cleansing",
    "classify",
    "cn_match",
    "standard_run",
    "cde_run",
    "ctr_run",
    "institution_name_run",
    "cn_eng_mixed_cleansing_run",
    "cn_pure_cleansing_run",
    "eng_pure_cleansing_run",
    "none_lang_cleansing_run",
    "classify_run",
    "cn_match_run",
]
