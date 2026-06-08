"""trials-spider ORM 模型包

所有 model 均继承 ``database.model.Base``。``create_tables()`` 会按数据库文件名
仅创建对应 ``database/models/<模块>.py`` 中的表（见 ``database/setup/registry.py``）。

使用方式：

    import database.models  # noqa: F401 — 注册 ORM 元数据（可选，create_tables 会按需加载）
    from database import init_db, create_tables

    init_db(db_path="path/to/spider-cde-trial.db")
    create_tables()  # 仅创建 cde_trial 模块中的表

    from database import SessionLocal
    with SessionLocal() as session:
        rows = session.query(CDETrial).all()
"""

# CDE 临床试验

# CDE 药品审评

from .cde import (
    CDEAccept,
    CDEAcceptReview,
    CDEBreakthrough,
    CDEChemicalDrug,
    CDECommunication,
    CDEConsultation,
    CDEDefault,
    CDEMarketDrug,
    CDEMaterialApi,
    CDEMaterialCertificate,
    CDEMaterialPackage,
    CDEPriority,
    CDEProblem,
    CDEReviewDirect,
    CDEReviewNew,
    CDEReviewSupplement,
    CDETimelineAccept,
    CDETimelineCompany,
)
from .cde_trial import (
    CDETrial,
    CDETrialChangeLog,
    CDETrialDrug,
    CDETrialEthic,
    CDETrialInstitution,
    CDETrialInvestigator,
    CDETrialSponsor,
    CDETrialStatistic,
)

# CFDI
from .cfdi import (
    CFDIInspection,
    CFDIInstitution,
    CFDIInstitutionChange,
    CFDIInvestigator,
)

# ChiCTR
from .chictr import (
    CTRTrial,
    CTRTrialChange,
    CTRTrialChangeDetail,
    CTRTrialDetail,
    CTRTrialDisease,
    CTRTrialEthic,
    CTRTrialInstitution,
    CTRTrialInvestigator,
)

# 企业标准化
from .company import (
    TrialCompany,
    TrialCompanyName,
)

# 药品标准化
from .drug import (
    TrialDrug,
    TrialDrugName,
)

# 伦理委员会标准化
from .ethic_committee import (
    TrialEthicCommittee,
    TrialEthicCommitteeApproval,
)

# 机构标准?
from .institution import (
    TrialInstitution,
    TrialInstitutionName,
    TrialInstitutionSimilarity,
)

# 研究者标准化
from .investigator import (
    TrialInvestigator,
    TrialInvestigatorName,
)

# 行政区划
from .region import (
    RegionCountryCode,
    RegionDmfwMca,
    RegionStandardFlat,
    RegionXzqhMca,
)

__all__ = [
    # cde_trial
    "CDETrial",
    "CDETrialChangeLog",
    "CDETrialDrug",
    "CDETrialEthic",
    "CDETrialInstitution",
    "CDETrialInvestigator",
    "CDETrialSponsor",
    "CDETrialStatistic",
    # cde
    "CDEAccept",
    "CDEAcceptReview",
    "CDEReviewNew",
    "CDEReviewSupplement",
    "CDEReviewDirect",
    "CDECommunication",
    "CDETimelineAccept",
    "CDETimelineCompany",
    "CDEPriority",
    "CDEBreakthrough",
    "CDEConsultation",
    "CDEProblem",
    "CDEDefault",
    "CDEMarketDrug",
    "CDEMaterialApi",
    "CDEMaterialCertificate",
    "CDEMaterialPackage",
    "CDEChemicalDrug",
    # CFDI
    "CFDIInstitution",
    "CFDIInvestigator",
    "CFDIInspection",
    "CFDIInstitutionChange",
    # chictr
    "CTRTrial",
    "CTRTrialDetail",
    "CTRTrialDisease",
    "CTRTrialEthic",
    "CTRTrialInstitution",
    "CTRTrialInvestigator",
    "CTRTrialChangeDetail",
    "CTRTrialChange",
    # institution
    "TrialInstitution",
    "TrialInstitutionName",
    "TrialInstitutionSimilarity",
    # investigator
    "TrialInvestigator",
    "TrialInvestigatorName",
    # company
    "TrialCompany",
    "TrialCompanyName",
    # ethic_committee
    "TrialEthicCommittee",
    "TrialEthicCommitteeApproval",
    # drug
    "TrialDrug",
    "TrialDrugName",
    # region
    "RegionXzqhMca",
    "RegionDmfwMca",
    "RegionCountryCode",
    "RegionStandardFlat",
]
