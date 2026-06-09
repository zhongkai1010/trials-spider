"""机构名称清理与映射。

依次执行 13 个 Worker，每个 Worker 继承 BaseWorker 并实现 execute()。
"""

import database.models  # noqa: F401 — 注册 ORM 表元数据
from common.runner import run_standard_pipeline
from workers import (
    CdeTrialWorker,
    ClassifyWorker,
    CnBaiduBaikeWorker,
    CnEngMixedCleansingWorker,
    CnMatchWorker,
    CnPureCleansingWorker,
    CnSimilarityWorker,
    CnSimilarityApplyWorker,
    CtrWorker,
    EngPureCleansingWorker,
    NoneLangCleansingWorker,
    NormalizeNameWorker,
    StandardWorker,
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
]

if __name__ == "__main__":
    run_standard_pipeline(_WORKER_CLASSES, __file__)
