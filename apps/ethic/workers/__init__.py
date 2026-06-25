"""伦理委员会名称清理与标准化 Workers 包。

目录按执行顺序命名（``1_cde`` ~ ``12_clean_chictr``），
通过此文件保持统一导入路径。
"""

from common.worker_registry import register_worker

_WORKER_DIRS = {
    "cde": "1_cde",
    "chictr": "2_chictr",
    "normalize_name": "3_normalize_name",
    "cn_eng_mixed_cleansing": "4_cn_eng_mixed_cleansing",
    "cn_pure_cleansing": "5_cn_pure_cleansing",
    "eng_pure_cleansing": "6_eng_pure_cleansing",
    "none_lang_cleansing": "7_none_lang_cleansing",
    "group_merge": "8_group_merge",
    "match_institution": "9_match_institution",
    "match_ethic": "10_match_ethic",
    "clean_cde_trial": "11_clean_cde_trial",
    "clean_chictr": "12_clean_chictr",
}

_WORKER_CLASSES = {
    "cde": "CdeEthicWorker",
    "chictr": "ChictrEthicWorker",
    "normalize_name": "NormalizeNameWorker",
    "cn_eng_mixed_cleansing": "CnEngMixedCleansingWorker",
    "cn_pure_cleansing": "CnPureCleansingWorker",
    "eng_pure_cleansing": "EngPureCleansingWorker",
    "none_lang_cleansing": "NoneLangCleansingWorker",
    "group_merge": "GroupMergeWorker",
    "match_institution": "MatchInstitutionWorker",
    "match_ethic": "MatchEthicWorker",
    "clean_cde_trial": "CleanCdeTrialWorker",
    "clean_chictr": "CleanChictrWorker",
}

CdeEthicWorker = register_worker("cde", _WORKER_DIRS, _WORKER_CLASSES, __name__)
ChictrEthicWorker = register_worker("chictr", _WORKER_DIRS, _WORKER_CLASSES, __name__)
NormalizeNameWorker = register_worker("normalize_name", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CnEngMixedCleansingWorker = register_worker("cn_eng_mixed_cleansing", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CnPureCleansingWorker = register_worker("cn_pure_cleansing", _WORKER_DIRS, _WORKER_CLASSES, __name__)
EngPureCleansingWorker = register_worker("eng_pure_cleansing", _WORKER_DIRS, _WORKER_CLASSES, __name__)
NoneLangCleansingWorker = register_worker("none_lang_cleansing", _WORKER_DIRS, _WORKER_CLASSES, __name__)
GroupMergeWorker = register_worker("group_merge", _WORKER_DIRS, _WORKER_CLASSES, __name__)
MatchInstitutionWorker = register_worker("match_institution", _WORKER_DIRS, _WORKER_CLASSES, __name__)
MatchEthicWorker = register_worker("match_ethic", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CleanCdeTrialWorker = register_worker("clean_cde_trial", _WORKER_DIRS, _WORKER_CLASSES, __name__)
CleanChictrWorker = register_worker("clean_chictr", _WORKER_DIRS, _WORKER_CLASSES, __name__)

__all__ = [
    "CdeEthicWorker",
    "ChictrEthicWorker",
    "NormalizeNameWorker",
    "CnEngMixedCleansingWorker",
    "CnPureCleansingWorker",
    "EngPureCleansingWorker",
    "NoneLangCleansingWorker",
    "GroupMergeWorker",
    "MatchInstitutionWorker",
    "MatchEthicWorker",
    "CleanCdeTrialWorker",
    "CleanChictrWorker",
]
