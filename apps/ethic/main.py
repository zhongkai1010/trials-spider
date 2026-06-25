"""伦理委员会名称清理与标准化。

依次执行 12 个 Worker，从 CDE、ChiCTR 数据源收集伦理委员会名称，
规范化后按语言分类清洗，最终聚合写入标准伦理委员会表，
再匹配机构与伦理委员会关联，最后清洗源表数据。
"""

import database.models  # noqa: F401 — 注册 ORM 表元数据
from common.runner import run_standard_pipeline
from workers import (
    CdeEthicWorker,  # pyrefly: ignore
    ChictrEthicWorker,  # pyrefly: ignore
    CleanCdeTrialWorker,  # pyrefly: ignore
    CleanChictrWorker,  # pyrefly: ignore
    CnEngMixedCleansingWorker,  # pyrefly: ignore
    CnPureCleansingWorker,  # pyrefly: ignore
    EngPureCleansingWorker,  # pyrefly: ignore
    GroupMergeWorker,  # pyrefly: ignore
    MatchEthicWorker,  # pyrefly: ignore
    MatchInstitutionWorker,  # pyrefly: ignore
    NoneLangCleansingWorker,  # pyrefly: ignore
    NormalizeNameWorker,  # pyrefly: ignore
)

_WORKER_CLASSES = [
    CdeEthicWorker,
    ChictrEthicWorker,
    NormalizeNameWorker,
    CnEngMixedCleansingWorker,
    CnPureCleansingWorker,
    EngPureCleansingWorker,
    NoneLangCleansingWorker,
    GroupMergeWorker,
    MatchInstitutionWorker,
    MatchEthicWorker,
    CleanCdeTrialWorker,
    CleanChictrWorker,
]

if __name__ == "__main__":
    run_standard_pipeline(_WORKER_CLASSES, __file__)
