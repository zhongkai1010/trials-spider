"""研究者信息清理与映射。

依次执行 14 个 Worker，每个 Worker 继承 BaseWorker 并实现 execute()。
"""

import database.models  # noqa: F401 — 注册 ORM 表元数据
from common.runner import run_standard_pipeline
from workers import (
    CdeTrialInvestigatorStatisticsWorker,  # pyrefly: ignore
    CdeTrialWorker,  # pyrefly: ignore
    ClassifyWorker,  # pyrefly: ignore
    CleanCdeTrialWorker,  # pyrefly: ignore
    CleanCtrWorker,  # pyrefly: ignore
    CnEngMixedCleansingWorker,  # pyrefly: ignore
    CnMatchWorker,  # pyrefly: ignore
    CnPureCleansingWorker,  # pyrefly: ignore
    CtrWorker,  # pyrefly: ignore
    EngPureCleansingWorker,  # pyrefly: ignore
    InstitutionNameWorker,  # pyrefly: ignore
    NoneLangCleansingWorker,  # pyrefly: ignore
    NormalizeNameWorker,  # pyrefly: ignore
    StandardWorker,  # pyrefly: ignore
)

_WORKER_CLASSES = [
    StandardWorker,
    CdeTrialWorker,
    CtrWorker,
    InstitutionNameWorker,
    NormalizeNameWorker,
    CnEngMixedCleansingWorker,
    CnPureCleansingWorker,
    EngPureCleansingWorker,
    NoneLangCleansingWorker,
    ClassifyWorker,
    CnMatchWorker,
    CleanCdeTrialWorker,
    CdeTrialInvestigatorStatisticsWorker,
    CleanCtrWorker,
]


if __name__ == "__main__":
    run_standard_pipeline(_WORKER_CLASSES, __file__)
