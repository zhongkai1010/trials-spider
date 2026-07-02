"""研究者信息清理与映射 Workers 包.

目录按执行顺序命名（``1_standard`` ~ ``14_clean_ctr``），
通过此文件保持统一导入路径。
"""

from common.worker_registry import register_worker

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
    "clean_cde_trial": "12_clean_cde_trial",
    "cde_trial_investigator_statistics": "13_cde_trial_investigator_statistics",
    "clean_ctr": "14_clean_ctr",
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
    "clean_cde_trial": "CleanCdeTrialWorker",
    "cde_trial_investigator_statistics": "CdeTrialInvestigatorStatisticsWorker",
    "clean_ctr": "CleanCtrWorker",
}

StandardWorker = register_worker("standard", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CdeTrialWorker = register_worker("cde_trial", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CtrWorker = register_worker("ctr", _WORKER_DIRS, _WORKER_CLASSES, __name__)
InstitutionNameWorker = register_worker("institution_name", _WORKER_DIRS, _WORKER_CLASSES, __name__)
NormalizeNameWorker = register_worker("normalize_name", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CnEngMixedCleansingWorker = register_worker("cn_eng_mixed_cleansing", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CnPureCleansingWorker = register_worker("cn_pure_cleansing", _WORKER_DIRS, _WORKER_CLASSES, __name__)
EngPureCleansingWorker = register_worker("eng_pure_cleansing", _WORKER_DIRS, _WORKER_CLASSES, __name__)
NoneLangCleansingWorker = register_worker("none_lang_cleansing", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ClassifyWorker = register_worker("classify", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CnMatchWorker = register_worker("cn_match", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CleanCdeTrialWorker = register_worker("clean_cde_trial", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CdeTrialInvestigatorStatisticsWorker = register_worker(
    "cde_trial_investigator_statistics",
    _WORKER_DIRS,
    _WORKER_CLASSES,
    __name__,
)
CleanCtrWorker = register_worker("clean_ctr", _WORKER_DIRS, _WORKER_CLASSES, __name__)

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
    "CleanCdeTrialWorker",
    "CdeTrialInvestigatorStatisticsWorker",
    "CleanCtrWorker",
]
