"""机构名称清理与映射。

依次执行 16 个 Worker，每个 Worker 继承 BaseWorker 并实现 execute()。
"""

import database.models  # noqa: F401 — 注册 ORM 表元数据
from common.runner import run_standard_pipeline
from workers import (
    CdeTrialInstitutionStatisticsWorker,  # pyrefly: ignore
    CdeTrialWorker,  # pyrefly: ignore
    ClassifyWorker,  # pyrefly: ignore
    CleanCdeTrialWorker,  # pyrefly: ignore
    CleanCtrWorker,  # pyrefly: ignore
    CnBaiduBaikeWorker,  # pyrefly: ignore
    CnEngMixedCleansingWorker,  # pyrefly: ignore
    CnMatchWorker,  # pyrefly: ignore
    CnPureCleansingWorker,  # pyrefly: ignore
    CnSimilarityApplyWorker,  # pyrefly: ignore
    CnSimilarityWorker,  # pyrefly: ignore
    CtrWorker,  # pyrefly: ignore
    EngPureCleansingWorker,  # pyrefly: ignore
    InstitutionProjectPendingStatisticsWorker,  # pyrefly: ignore
    NoneLangCleansingWorker,  # pyrefly: ignore
    NormalizeNameWorker,  # pyrefly: ignore
    StandardWorker,  # pyrefly: ignore
)

_WORKER_CLASSES = [
    StandardWorker,
    CdeTrialWorker,
    CtrWorker,
    NormalizeNameWorker,
    CnEngMixedCleansingWorker,
    CnPureCleansingWorker,
    EngPureCleansingWorker,
    NoneLangCleansingWorker,
    ClassifyWorker,
    CnMatchWorker,
    CnBaiduBaikeWorker,
    CnSimilarityWorker,
    CnSimilarityApplyWorker,
    InstitutionProjectPendingStatisticsWorker,
    CleanCdeTrialWorker,
    CdeTrialInstitutionStatisticsWorker,
    CleanCtrWorker,
]

if __name__ == "__main__":
    run_standard_pipeline(_WORKER_CLASSES, __file__)
