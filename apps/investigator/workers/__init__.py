"""研究者信息清理与映射 Workers 包."""

import sys
from importlib import import_module

_WORKER_DIRS = {
    "standard": "1_standard",
    "cde_trial": "2_cde_trial",
    "ctr": "3_ctr",
    "institution_name": "4_institution_name",
    "normalize_name": "5_normalize_name",
    "cn_eng_mixed_cleansing": "6_cn_eng_mixed_cleansing",
    "cn_pure_cleansing": "7_cn_pure_cleansing",
    "eng_pure_cleansing": "8_eng_pure_cleansing",
    "none_lang_cleansing": "9_none_lang_cleansing",
    "classify": "10_classify",
    "cn_match": "11_cn_match",
}

_WORKER_CLASSES = {
    "standard": "StandardWorker",
    "cde_trial": "CdeTrialWorker",
    "ctr": "CtrWorker",
    "institution_name": "InstitutionNameWorker",
    "normalize_name": "NormalizeNameWorker",
    "cn_eng_mixed_cleansing": "CnEngMixedCleansingWorker",
    "cn_pure_cleansing": "CnPureCleansingWorker",
    "eng_pure_cleansing": "EngPureCleansingWorker",
    "none_lang_cleansing": "NoneLangCleansingWorker",
    "classify": "ClassifyWorker",
    "cn_match": "CnMatchWorker",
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
InstitutionNameWorker = _get_worker("institution_name")
NormalizeNameWorker = _get_worker("normalize_name")
CnEngMixedCleansingWorker = _get_worker("cn_eng_mixed_cleansing")
CnPureCleansingWorker = _get_worker("cn_pure_cleansing")
EngPureCleansingWorker = _get_worker("eng_pure_cleansing")
NoneLangCleansingWorker = _get_worker("none_lang_cleansing")
ClassifyWorker = _get_worker("classify")
CnMatchWorker = _get_worker("cn_match")

__all__ = [
    "StandardWorker",
    "CdeTrialWorker",
    "CtrWorker",
    "InstitutionNameWorker",
    "NormalizeNameWorker",
    "CnEngMixedCleansingWorker",
    "CnPureCleansingWorker",
    "EngPureCleansingWorker",
    "NoneLangCleansingWorker",
    "ClassifyWorker",
    "CnMatchWorker",
]
