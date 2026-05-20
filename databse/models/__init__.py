"""trials-spider ORM 模型包

所有 model 均继承 ``databse.base.Base``，通过 ``Base.metadata.create_all(bind=engine)``
统一建表。

使用方式：

    from databse import init_db, create_tables
    from databse.models import *  # noqa: F401, F403

    init_db(db_path="path/to/spider-cde-trial.db")
    create_tables()

    from databse.base import SessionLocal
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
)
from .cde_trial import (
    CDETrial,
    CDETrialChangeLog,
    CDETrialDrug,
    CDETrialEthic,
    CDETrialInstitution,
    CDETrialInvestigator,
    CDETrialSponsor,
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
    CTRTrialInstitution,
    CTRTrialInvestigator,
)

# 机构标准?
from .institution import (
    TrialInstitutionName,
    TrialInstitutionSimilarity,
    TrialStandardInstitution,
)

# 研究者标准化
from .investigator import (
    TrialInvestigatorName,
    TrialStandardInvestigator,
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
    # cde
    "CDEAccept",
    "CDEAcceptReview",
    "CDEReviewNew",
    "CDEReviewSupplement",
    "CDEReviewDirect",
    "CDECommunication",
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
    "CTRTrialInstitution",
    "CTRTrialInvestigator",
    "CTRTrialChangeDetail",
    "CTRTrialChange",
    # institution
    "TrialInstitutionName",
    "TrialStandardInstitution",
    "TrialInstitutionSimilarity",
    # investigator
    "TrialInvestigatorName",
    "TrialStandardInvestigator",
    # region
    "RegionXzqhMca",
    "RegionDmfwMca",
    "RegionCountryCode",
    "RegionStandardFlat",
]
