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

from .cde.cde_accept import CDEAccept
from .cde.cde_accept_review import CDEAcceptReview
from .cde.cde_breakthrough import CDEBreakthrough
from .cde.cde_chemical_drug import CDEChemicalDrug
from .cde.cde_communication import CDECommunication
from .cde.cde_conditional import CDEConditional
from .cde.cde_default import CDEDefault
from .cde.cde_market_drug import CDEMarketDrug
from .cde.cde_material_api import CDEMaterialApi
from .cde.cde_material_certificate import CDEMaterialCertificate
from .cde.cde_material_package import CDEMaterialPackage
from .cde.cde_priority import CDEPriority
from .cde.cde_problem import CDEProblem
from .cde.cde_review_direct import CDEReviewDirect
from .cde.cde_review_new import CDEReviewNew
from .cde.cde_review_supplement import CDEReviewSupplement
from .cde.cde_timeline_accept import CDETimelineAccept
from .cde.cde_timeline_company import CDETimelineCompany
from .cde.cde_trial import CDETrial
from .cde_trial.cde_trial_change_log import CDETrialChangeLog
from .cde_trial.cde_trial_drug import CDETrialDrug
from .cde_trial.cde_trial_ethic import CDETrialEthic
from .cde_trial.cde_trial_institution import CDETrialInstitution
from .cde_trial.cde_trial_institution_statistic import CDETrialInstitutionStatistic
from .cde_trial.cde_trial_investigator import CDETrialInvestigator
from .cde_trial.cde_trial_investigator_statistic import CDETrialInvestigatorStatistic
from .cde_trial.cde_trial_sponsor import CDETrialSponsor
from .cde_trial.cde_trial_sponsor_statistic import CDETrialSponsorStatistic
from .cfdi.cfdi_inspection import CFDIInspection
from .cfdi.cfdi_institution import CFDIInstitution
from .cfdi.cfdi_institution_change import CFDIInstitutionChange
from .cfdi.cfdi_institution_fetch_log import CFDIInstitutionFetchLog
from .cfdi.cfdi_investigator import CFDIInvestigator
from .cfdi.cfdi_specialty import CFDISpecialty
from .chictr.ctr_trial import CTRTrial
from .chictr.ctr_trial_change import CTRTrialChange
from .chictr.ctr_trial_change_detail import CTRTrialChangeDetail
from .chictr.ctr_trial_detail import CTRTrialDetail
from .chictr.ctr_trial_disease import CTRTrialDisease
from .chictr.ctr_trial_ethic import CTRTrialEthic
from .chictr.ctr_trial_institution import CTRTrialInstitution
from .chictr.ctr_trial_investigator import CTRTrialInvestigator
from .company.trials_company import TrialCompany
from .company.trials_company_event import TrialCompanyEvent
from .drug.trials_drug import TrialDrug
from .drug.trials_drug_name import TrialDrugName
from .ethic.trials_ethic_committee import TrialEthicCommittee
from .ethic.trials_ethic_committee_approval import TrialEthicCommitteeApproval
from .institution.trials_institution import TrialInstitution
from .institution.trials_institution_project import TrialInstitutionProject
from .institution.trials_institution_project_pending_statistic import TrialInstitutionProjectPendingStatistic
from .institution.trials_institution_similarity import TrialInstitutionSimilarity
from .investigator.trials_investigator import TrialInvestigator
from .investigator.trials_investigator_project import TrialInvestigatorProject
from .region.region_country_code import RegionCountryCode
from .region.region_dmfw_mca import RegionDmfwMca
from .region.region_standard_flat import RegionStandardFlat
from .region.region_xzqh_mca import RegionXzqhMca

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
    "TrialInstitutionProjectPendingStatistic",
    "TrialInstitutionSimilarity",
    "TrialInvestigator",
    "TrialInvestigatorProject",
    "RegionCountryCode",
    "RegionDmfwMca",
    "RegionStandardFlat",
    "RegionXzqhMca",
]
