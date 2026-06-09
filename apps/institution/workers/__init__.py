"""机构名称清理与映射 Workers 包。

目录按执行顺序命名（``1_standard`` ~ ``13_cn_similarity_apply``），
通过此文件保持统一导入路径。
"""

import sys
from importlib import import_module

_WORKER_DIRS = {
    "standard": "1_standard",
    "cde_trial": "2_cde_trial",
    "ctr": "3_ctr",
    "normalize_name": "4_normalize_name",
    "cn_eng_mixed_cleansing": "5_cn_eng_mixed_cleansing",
    "cn_pure_cleansing": "6_cn_pure_cleansing",
    "eng_pure_cleansing": "7_eng_pure_cleansing",
    "none_lang_cleansing": "8_none_lang_cleansing",
    "classify": "9_classify",
    "cn_match": "10_cn_match",
    "cn_baidu_baike": "11_cn_baidu_baike",
    "cn_similarity": "12_cn_similarity",
    "cn_similarity_apply": "13_cn_similarity_apply",
}

_WORKER_CLASSES = {
    "standard": "StandardWorker",
    "cde_trial": "CdeTrialWorker",
    "ctr": "CtrWorker",
    "normalize_name": "NormalizeNameWorker",
    "cn_eng_mixed_cleansing": "CnEngMixedCleansingWorker",
    "cn_pure_cleansing": "CnPureCleansingWorker",
    "eng_pure_cleansing": "EngPureCleansingWorker",
    "none_lang_cleansing": "NoneLangCleansingWorker",
    "classify": "ClassifyWorker",
    "cn_match": "CnMatchWorker",
    "cn_baidu_baike": "CnBaiduBaikeWorker",
    "cn_similarity": "CnSimilarityWorker",
    "cn_similarity_apply": "CnSimilarityApplyWorker",
}


def _get_worker(name: str):
    new_dir = _WORKER_DIRS[name]
    class_name = _WORKER_CLASSES[name]
    pkg = __name__
    module = import_module(f".{new_dir}", package=pkg)
    sys.modules[f"{pkg}.{name}"] = module
    sys.modules[f"{pkg}.{new_dir}"] = module
    return getattr(module, class_name)


StandardWorker = _get_worker("standard")
CdeTrialWorker = _get_worker("cde_trial")
CtrWorker = _get_worker("ctr")
NormalizeNameWorker = _get_worker("normalize_name")
CnEngMixedCleansingWorker = _get_worker("cn_eng_mixed_cleansing")
CnPureCleansingWorker = _get_worker("cn_pure_cleansing")
EngPureCleansingWorker = _get_worker("eng_pure_cleansing")
NoneLangCleansingWorker = _get_worker("none_lang_cleansing")
ClassifyWorker = _get_worker("classify")
CnMatchWorker = _get_worker("cn_match")
CnBaiduBaikeWorker = _get_worker("cn_baidu_baike")
CnSimilarityWorker = _get_worker("cn_similarity")
CnSimilarityApplyWorker = _get_worker("cn_similarity_apply")

__all__ = [
    "StandardWorker",
    "CdeTrialWorker",
    "CtrWorker",
    "NormalizeNameWorker",
    "CnEngMixedCleansingWorker",
    "CnPureCleansingWorker",
    "EngPureCleansingWorker",
    "NoneLangCleansingWorker",
    "ClassifyWorker",
    "CnMatchWorker",
    "CnBaiduBaikeWorker",
    "CnSimilarityWorker",
    "CnSimilarityApplyWorker",
]
