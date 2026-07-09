"""机构名称清理与映射 Workers 包。

目录按执行顺序命名（``1_standard`` ~ ``16_clean_ctr``），
通过此文件保持统一导入路径。
"""

from common.worker_registry import register_worker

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
    "project_pending_statistics": "17_project_pending_statistics",
    "clean_cde_trial": "14_clean_cde_trial",
    "cde_trial_institution_statistics": "15_cde_trial_institution_statistics",
    "clean_ctr": "16_clean_ctr",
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
    "project_pending_statistics": "InstitutionProjectPendingStatisticsWorker",
    "clean_cde_trial": "CleanCdeTrialWorker",
    "cde_trial_institution_statistics": "CdeTrialInstitutionStatisticsWorker",
    "clean_ctr": "CleanCtrWorker",
}


StandardWorker = register_worker("standard", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CdeTrialWorker = register_worker("cde_trial", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CtrWorker = register_worker("ctr", _WORKER_DIRS, _WORKER_CLASSES, __name__)
NormalizeNameWorker = register_worker("normalize_name", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CnEngMixedCleansingWorker = register_worker("cn_eng_mixed_cleansing", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CnPureCleansingWorker = register_worker("cn_pure_cleansing", _WORKER_DIRS, _WORKER_CLASSES, __name__)
EngPureCleansingWorker = register_worker("eng_pure_cleansing", _WORKER_DIRS, _WORKER_CLASSES, __name__)
NoneLangCleansingWorker = register_worker("none_lang_cleansing", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ClassifyWorker = register_worker("classify", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CnMatchWorker = register_worker("cn_match", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CnBaiduBaikeWorker = register_worker("cn_baidu_baike", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CnSimilarityWorker = register_worker("cn_similarity", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CnSimilarityApplyWorker = register_worker("cn_similarity_apply", _WORKER_DIRS, _WORKER_CLASSES, __name__)
InstitutionProjectPendingStatisticsWorker = register_worker("project_pending_statistics", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CleanCdeTrialWorker = register_worker("clean_cde_trial", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CdeTrialInstitutionStatisticsWorker = register_worker(
    "cde_trial_institution_statistics",
    _WORKER_DIRS,
    _WORKER_CLASSES,
    __name__,
)
CleanCtrWorker = register_worker("clean_ctr", _WORKER_DIRS, _WORKER_CLASSES, __name__)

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
    "InstitutionProjectPendingStatisticsWorker",
    "CleanCdeTrialWorker",
    "CdeTrialInstitutionStatisticsWorker",
    "CleanCtrWorker",
]
