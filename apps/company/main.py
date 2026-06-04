"""申办方名称清理与标准化。

依次执行 10 个 Worker，从 CDE、CDE 临床试验数据源收集申办方名称，
规范化后按语言分类清洗、去噪声、聚合标准表、中文 API 匹配。
"""

import database.models  # noqa: F401 — 注册 ORM 表元数据
from common.runner import run_standard_pipeline
from workers import (
    CdeCompanyWorker,
    CdeTrialCompanyWorker,
    CnEngMixedCleansingWorker,
    CnMatchWorker,
    CnPureCleansingWorker,
    EngPureCleansingWorker,
    GroupMergeWorker,
    NameNoiseWorker,
    NoneLangCleansingWorker,
    NormalizeNameWorker,
)

_WORKER_CLASSES = [
    CdeCompanyWorker,
    CdeTrialCompanyWorker,
    NormalizeNameWorker,
    CnEngMixedCleansingWorker,
    CnPureCleansingWorker,
    EngPureCleansingWorker,
    NoneLangCleansingWorker,
    NameNoiseWorker,
    GroupMergeWorker,
    CnMatchWorker,
]

if __name__ == "__main__":
    run_standard_pipeline(_WORKER_CLASSES, __file__)
