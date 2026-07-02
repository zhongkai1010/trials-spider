"""申办方名称清理与标准化。

依次执行 13 个 Worker，从 CDE、CDE 临床试验数据源收集申办方名称，
规范化后按语言分类清洗、聚合标准表、NMPA 匹配与 aliases 中文匹配，
最后清洗 CDE 时间线源表与 CDE 试验申办方数据，并汇总申办方维度试验统计。
"""

import database.models  # noqa: F401 — 注册 ORM 表元数据
from common.runner import run_standard_pipeline
from workers import (
    CdeCompanyWorker,  # pyrefly: ignore
    CdeTrialCompanyWorker,  # pyrefly: ignore
    CdeTrialSponsorStatisticsWorker,  # pyrefly: ignore
    CleanCdeTrialWorker,  # pyrefly: ignore
    CleanCdeWorker,  # pyrefly: ignore
    CnEngMixedCleansingWorker,  # pyrefly: ignore
    CnMatchNmpaWorker,  # pyrefly: ignore
    CnMatchWorker,  # pyrefly: ignore
    CnPureCleansingWorker,  # pyrefly: ignore
    EngPureCleansingWorker,  # pyrefly: ignore
    GroupMergeWorker,  # pyrefly: ignore
    NoneLangCleansingWorker,  # pyrefly: ignore
    NormalizeNameWorker,  # pyrefly: ignore
)

_WORKER_CLASSES = [
    CdeCompanyWorker,
    CdeTrialCompanyWorker,
    NormalizeNameWorker,
    CnEngMixedCleansingWorker,
    CnPureCleansingWorker,
    EngPureCleansingWorker,
    NoneLangCleansingWorker,
    GroupMergeWorker,
    CnMatchNmpaWorker,
    CnMatchWorker,
    CleanCdeWorker,
    CleanCdeTrialWorker,
    CdeTrialSponsorStatisticsWorker,
]

if __name__ == "__main__":
    run_standard_pipeline(_WORKER_CLASSES, __file__)
