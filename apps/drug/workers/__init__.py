"""试验用药品名称清理与标准化 Workers 包。

目录按执行顺序命名（``1_cde`` ~ ``11_clean_cde_trial``），
通过此文件保持统一导入路径。
"""

from common.worker_registry import register_worker

_WORKER_DIRS = {
    "cde": "1_cde",
    "cde_trial": "2_cde_trial",
    "normalize_name": "3_normalize_name",
    "cn_eng_mixed_cleansing": "4_cn_eng_mixed_cleansing",
    "cn_pure_cleansing": "5_cn_pure_cleansing",
    "eng_pure_cleansing": "6_eng_pure_cleansing",
    "none_lang_cleansing": "7_none_lang_cleansing",
    "group_merge": "8_group_merge",
    "cn_match": "9_cn_match",
    "clean_cde": "10_clean_cde",
    "clean_cde_trial": "11_clean_cde_trial",
}

_WORKER_CLASSES = {
    "cde": "CdeDrugWorker",
    "cde_trial": "CdeTrialDrugWorker",
    "normalize_name": "NormalizeNameWorker",
    "cn_eng_mixed_cleansing": "CnEngMixedCleansingWorker",
    "cn_pure_cleansing": "CnPureCleansingWorker",
    "eng_pure_cleansing": "EngPureCleansingWorker",
    "none_lang_cleansing": "NoneLangCleansingWorker",
    "group_merge": "GroupMergeWorker",
    "cn_match": "CnMatchWorker",
    "clean_cde": "CleanCdeWorker",
    "clean_cde_trial": "CleanCdeTrialWorker",
}


CdeDrugWorker = register_worker("cde", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CdeTrialDrugWorker = register_worker("cde_trial", _WORKER_DIRS, _WORKER_CLASSES, __name__)
NormalizeNameWorker = register_worker("normalize_name", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CnEngMixedCleansingWorker = register_worker("cn_eng_mixed_cleansing", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CnPureCleansingWorker = register_worker("cn_pure_cleansing", _WORKER_DIRS, _WORKER_CLASSES, __name__)
EngPureCleansingWorker = register_worker("eng_pure_cleansing", _WORKER_DIRS, _WORKER_CLASSES, __name__)
NoneLangCleansingWorker = register_worker("none_lang_cleansing", _WORKER_DIRS, _WORKER_CLASSES, __name__)
GroupMergeWorker = register_worker("group_merge", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CnMatchWorker = register_worker("cn_match", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CleanCdeWorker = register_worker("clean_cde", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CleanCdeTrialWorker = register_worker("clean_cde_trial", _WORKER_DIRS, _WORKER_CLASSES, __name__)

__all__ = [
    "CdeDrugWorker",
    "CdeTrialDrugWorker",
    "NormalizeNameWorker",
    "CnEngMixedCleansingWorker",
    "CnPureCleansingWorker",
    "EngPureCleansingWorker",
    "NoneLangCleansingWorker",
    "GroupMergeWorker",
    "CnMatchWorker",
    "CleanCdeWorker",
    "CleanCdeTrialWorker",
]
