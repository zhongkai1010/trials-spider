"""trials-spider ORM 模型包

所有 model 均继承 ``database.model.BaseModel``。每个表对应一个独立文件，
``create_tables()`` 会按数据库文件名仅创建对应模块中的表
（见 ``database/setup/registry.py``）。

使用方式::

    import database.models  # noqa: F401
    from database import init_db, create_tables

    init_db(db_path="path/to/spider-cde-trial.db")
    create_tables()

    from database import SessionLocal
    with SessionLocal() as session:
        rows = session.query(CDETrial).all()
"""

from .cde_accept import CDEAccept
from .cde_accept_review import CDEAcceptReview
from .cde_breakthrough import CDEBreakthrough
from .cde_chemical_drug import CDEChemicalDrug
from .cde_communication import CDECommunication
from .cde_conditional import CDEConditional
from .cde_default import CDEDefault
from .cde_market_drug import CDEMarketDrug
from .cde_material_api import CDEMaterialApi
from .cde_material_certificate import CDEMaterialCertificate
from .cde_material_package import CDEMaterialPackage
from .cde_priority import CDEPriority
from .cde_problem import CDEProblem
from .cde_review_direct import CDEReviewDirect
from .cde_review_new import CDEReviewNew
from .cde_review_supplement import CDEReviewSupplement
from .cde_timeline_accept import CDETimelineAccept
from .cde_timeline_company import CDETimelineCompany
from .cde_trial import CDETrial
from .cde_trial_change_log import CDETrialChangeLog
from .cde_trial_drug import CDETrialDrug
from .cde_trial_ethic import CDETrialEthic
from .cde_trial_institution import CDETrialInstitution
from .cde_trial_institution_statistic import CDETrialInstitutionStatistic
from .cde_trial_investigator import CDETrialInvestigator
from .cde_trial_investigator_statistic import CDETrialInvestigatorStatistic
from .cde_trial_sponsor import CDETrialSponsor
from .cde_trial_sponsor_statistic import CDETrialSponsorStatistic
from .cfdi_inspection import CFDIInspection
from .cfdi_institution_fetch_log import CFDIInstitutionFetchLog
from .cfdi_institution import CFDIInstitution
from .cfdi_institution_change import CFDIInstitutionChange
from .cfdi_investigator import CFDIInvestigator
from .cfdi_specialty import CFDISpecialty
from .ctr_trial import CTRTrial
from .ctr_trial_change import CTRTrialChange
from .ctr_trial_change_detail import CTRTrialChangeDetail
from .ctr_trial_detail import CTRTrialDetail
from .ctr_trial_disease import CTRTrialDisease
from .ctr_trial_ethic import CTRTrialEthic
from .ctr_trial_institution import CTRTrialInstitution
from .ctr_trial_investigator import CTRTrialInvestigator
from .region_country_code import RegionCountryCode
from .region_dmfw_mca import RegionDmfwMca
from .region_standard_flat import RegionStandardFlat
from .region_xzqh_mca import RegionXzqhMca
from .trials_company import TrialCompany
from .trials_company_event import TrialCompanyEvent
from .trials_drug import TrialDrug
from .trials_drug_name import TrialDrugName
from .trials_ethic_committee import TrialEthicCommittee
from .trials_ethic_committee_approval import TrialEthicCommitteeApproval
from .trials_institution import TrialInstitution
from .trials_institution_project import TrialInstitutionProject
from .trials_institution_similarity import TrialInstitutionSimilarity
from .trials_investigator import TrialInvestigator
from .trials_investigator_project import TrialInvestigatorProject

__all__ = [
    "CDEAccept",
    "CDEAcceptReview",
    "CDEBreakthrough",
    "CDEChemicalDrug",
    "CDECommunication",
    "CDEConditional",
    "CDEDefault",
    "CDEMarketDrug",
    "CDEMaterialApi",
    "CDEMaterialCertificate",
    "CDEMaterialPackage",
    "CDEPriority",
    "CDEProblem",
    "CDEReviewDirect",
    "CDEReviewNew",
    "CDEReviewSupplement",
    "CDETimelineAccept",
    "CDETimelineCompany",
    "CDETrial",
    "CDETrialChangeLog",
    "CDETrialDrug",
    "CDETrialEthic",
    "CDETrialInstitution",
    "CDETrialInvestigator",
    "CDETrialSponsor",
    "CDETrialSponsorStatistic",
    "CDETrialInstitutionStatistic",
    "CDETrialInvestigatorStatistic",
    "CFDIInspection",
    "CFDIInstitutionFetchLog",
    "CFDIInstitution",
    "CFDIInstitutionChange",
    "CFDIInvestigator",
    "CFDISpecialty",
    "CTRTrial",
    "CTRTrialChange",
    "CTRTrialChangeDetail",
    "CTRTrialDetail",
    "CTRTrialDisease",
    "CTRTrialEthic",
    "CTRTrialInstitution",
    "CTRTrialInvestigator",
    "TrialCompany",
    "TrialCompanyEvent",
    "TrialDrug",
    "TrialDrugName",
    "TrialEthicCommittee",
    "TrialEthicCommitteeApproval",
    "TrialInstitution",
    "TrialInstitutionProject",
    "TrialInstitutionSimilarity",
    "TrialInvestigator",
    "TrialInvestigatorProject",
    "RegionCountryCode",
    "RegionDmfwMca",
    "RegionStandardFlat",
    "RegionXzqhMca",
]
