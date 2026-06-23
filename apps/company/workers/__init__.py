"""申办方名称清理与标准化 Workers 包。

目录按执行顺序命名（``1_cde`` ~ ``11_timeline_company_clean``），
通过此文件保持统一导入路径。
"""

import sys
from importlib import import_module

_WORKER_DIRS = {
    "cde": "1_cde",
    "cde_trial": "2_cde_trial",
    "normalize_name": "3_normalize_name",
    "cn_eng_mixed_cleansing": "4_cn_eng_mixed_cleansing",
    "cn_pure_cleansing": "5_cn_pure_cleansing",
    "eng_pure_cleansing": "6_eng_pure_cleansing",
    "none_lang_cleansing": "7_none_lang_cleansing",
    "group_merge": "8_group_merge",
    "cn_match_nmpa": "9_cn_match_nmpa",
    "cn_match": "10_cn_match",
    "timeline_company_clean": "11_timeline_company_clean",
}

_WORKER_CLASSES = {
    "cde": "CdeCompanyWorker",
    "cde_trial": "CdeTrialCompanyWorker",
    "normalize_name": "NormalizeNameWorker",
    "cn_eng_mixed_cleansing": "CnEngMixedCleansingWorker",
    "cn_pure_cleansing": "CnPureCleansingWorker",
    "eng_pure_cleansing": "EngPureCleansingWorker",
    "none_lang_cleansing": "NoneLangCleansingWorker",
    "group_merge": "GroupMergeWorker",
    "cn_match_nmpa": "CnMatchNmpaWorker",
    "cn_match": "CnMatchWorker",
    "timeline_company_clean": "TimelineCompanyCleanWorker",
}


def _get_worker(name: str):
    new_dir = _WORKER_DIRS[name]
    class_name = _WORKER_CLASSES[name]
    pkg = __name__
    module = import_module(f".{new_dir}", package=pkg)
    sys.modules[f"{pkg}.{name}"] = module
    sys.modules[f"{pkg}.{new_dir}"] = module
    return getattr(module, class_name)


CdeCompanyWorker = _get_worker("cde")
CdeTrialCompanyWorker = _get_worker("cde_trial")
NormalizeNameWorker = _get_worker("normalize_name")
CnEngMixedCleansingWorker = _get_worker("cn_eng_mixed_cleansing")
CnPureCleansingWorker = _get_worker("cn_pure_cleansing")
EngPureCleansingWorker = _get_worker("eng_pure_cleansing")
NoneLangCleansingWorker = _get_worker("none_lang_cleansing")
GroupMergeWorker = _get_worker("group_merge")
CnMatchNmpaWorker = _get_worker("cn_match_nmpa")
CnMatchWorker = _get_worker("cn_match")
TimelineCompanyCleanWorker = _get_worker("timeline_company_clean")

__all__ = [
    "CdeCompanyWorker",
    "CdeTrialCompanyWorker",
    "NormalizeNameWorker",
    "CnEngMixedCleansingWorker",
    "CnPureCleansingWorker",
    "EngPureCleansingWorker",
    "NoneLangCleansingWorker",
    "GroupMergeWorker",
    "CnMatchNmpaWorker",
    "CnMatchWorker",
    "TimelineCompanyCleanWorker",
]
