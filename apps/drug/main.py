"""试验用药品名称清理与标准化。

依次执行 11 个 Worker，从 CDE 与 CDE 临床试验数据源收集药品名称，
规范化后按语言分类清洗、聚合标准表、中文 API 匹配，最后清洗 CDE 时间线源表与试验药物明细表。
"""

import database.models  # noqa: F401 — 注册 ORM 表元数据
from common.runner import run_standard_pipeline
from workers import (
    CdeDrugWorker,  # pyrefly: ignore
    CdeTrialDrugWorker,  # pyrefly: ignore
    CleanCdeWorker,  # pyrefly: ignore
    CleanCdeTrialWorker,  # pyrefly: ignore
    CnEngMixedCleansingWorker,  # pyrefly: ignore
    CnMatchWorker,  # pyrefly: ignore
    CnPureCleansingWorker,  # pyrefly: ignore
    EngPureCleansingWorker,  # pyrefly: ignore
    GroupMergeWorker,  # pyrefly: ignore
    NoneLangCleansingWorker,  # pyrefly: ignore
    NormalizeNameWorker,  # pyrefly: ignore
)

_WORKER_CLASSES = [
    CdeDrugWorker,
    CdeTrialDrugWorker,
    NormalizeNameWorker,
    CnEngMixedCleansingWorker,
    CnPureCleansingWorker,
    EngPureCleansingWorker,
    NoneLangCleansingWorker,
    GroupMergeWorker,
    CnMatchWorker,
    CleanCdeWorker,
    CleanCdeTrialWorker,
]

if __name__ == "__main__":
    run_standard_pipeline(_WORKER_CLASSES, __file__)
