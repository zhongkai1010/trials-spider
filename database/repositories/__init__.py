"""database/repositories — 数据访问层（Repository Pattern）

每个表一个文件，文件名与表名一致，提供 CRUD 及业务查询方法。

使用方式：

    from database import init_db
    import database as base
    from database.repositories import CDETrialRepository

    init_db(db_path="...")
    with base.SessionLocal() as session:
        repo = CDETrialRepository(session)
        trial = repo.get_by_registration_number("ChiCTR2000000000")
"""

from .base import BaseRepository
from .cde_accept import CDEAcceptRepository
from .cde_accept_review import CDEAcceptReviewRepository
from .cde_breakthrough import CDEBreakthroughRepository
from .cde_chemical_drug import CDEChemicalDrugRepository
from .cde_communication import CDECommunicationRepository
from .cde_conditional import CDEConditionalRepository
from .cde_default import CDEDefaultRepository
from .cde_market_drug import CDEMarketDrugRepository
from .cde_material_api import CDEMaterialApiRepository
from .cde_material_certificate import CDEMaterialCertificateRepository
from .cde_material_package import CDEMaterialPackageRepository
from .cde_priority import CDEPriorityRepository
from .cde_problem import CDEProblemRepository
from .cde_review_direct import CDEReviewDirectRepository
from .cde_review_new import CDEReviewNewRepository
from .cde_review_supplement import CDEReviewSupplementRepository
from .cde_timeline_accept import CDETimelineAcceptRepository
from .cde_timeline_company import CDETimelineCompanyRepository
from .cde_trial import CDETrialRepository
from .cde_trial_change_log import CDETrialChangeLogRepository
from .cde_trial_drug import CDETrialDrugRepository
from .cde_trial_ethic import CDETrialEthicRepository
from .cde_trial_institution import CDETrialInstitutionRepository
from .cde_trial_institution_statistic import CDETrialInstitutionStatisticRepository
from .cde_trial_investigator import CDETrialInvestigatorRepository
from .cde_trial_investigator_statistic import CDETrialInvestigatorStatisticRepository
from .cde_trial_sponsor import CDETrialSponsorRepository
from .cde_trial_sponsor_statistic import CDETrialSponsorStatisticRepository
from .cfdi_inspection import CFDIInspectionRepository
from .cfdi_institution import CFDIInstitutionRepository
from .cfdi_institution_change import CFDIInstitutionChangeRepository
from .cfdi_investigator import CFDIInvestigatorRepository
from .cfdi_specialty import CFDISpecialtyRepository
from .ctr_trial import CTRTrialRepository
from .ctr_trial_change import CTRTrialChangeRepository
from .ctr_trial_change_detail import CTRTrialChangeDetailRepository
from .ctr_trial_detail import CTRTrialDetailRepository
from .ctr_trial_disease import CTRTrialDiseaseRepository
from .ctr_trial_ethic import CTRTrialEthicRepository
from .ctr_trial_institution import CTRTrialInstitutionRepository
from .ctr_trial_investigator import CTRTrialInvestigatorRepository
from .region_country_code import RegionCountryCodeRepository
from .region_dmfw_mca import RegionDmfwMcaRepository
from .region_standard_flat import RegionStandardFlatRepository
from .region_xzqh_mca import RegionXzqhMcaRepository
from .trials_company import TrialCompanyRepository
from .trials_company_event import TrialsCompanyEventRepository
from .trials_drug import TrialDrugRepository
from .trials_drug_name import TrialsDrugNameRepository
from .trials_ethic_committee import TrialEthicCommitteeRepository
from .trials_ethic_committee_approval import TrialsEthicCommitteeApprovalRepository
from .trials_institution import TrialInstitutionRepository
from .trials_institution_project import TrialsInstitutionProjectRepository
from .trials_institution_similarity import TrialsInstitutionSimilarityRepository
from .trials_investigator import TrialInvestigatorRepository
from .trials_investigator_project import TrialsInvestigatorProjectRepository

__all__ = [
    "BaseRepository",
    "CDEAcceptRepository",
    "CDEAcceptReviewRepository",
    "CDEBreakthroughRepository",
    "CDEChemicalDrugRepository",
    "CDECommunicationRepository",
    "CDEConditionalRepository",
    "CDEDefaultRepository",
    "CDEMarketDrugRepository",
    "CDEMaterialApiRepository",
    "CDEMaterialCertificateRepository",
    "CDEMaterialPackageRepository",
    "CDEPriorityRepository",
    "CDEProblemRepository",
    "CDEReviewDirectRepository",
    "CDEReviewNewRepository",
    "CDEReviewSupplementRepository",
    "CDETimelineAcceptRepository",
    "CDETimelineCompanyRepository",
    "CDETrialRepository",
    "CDETrialChangeLogRepository",
    "CDETrialDrugRepository",
    "CDETrialEthicRepository",
    "CDETrialInstitutionRepository",
    "CDETrialInvestigatorRepository",
    "CDETrialSponsorRepository",
    "CDETrialSponsorStatisticRepository",
    "CDETrialInstitutionStatisticRepository",
    "CDETrialInvestigatorStatisticRepository",
    "CFDIInspectionRepository",
    "CFDIInstitutionChangeRepository",
    "CFDIInstitutionRepository",
    "CFDIInvestigatorRepository",
    "CFDISpecialtyRepository",
    "CTRTrialRepository",
    "CTRTrialChangeDetailRepository",
    "CTRTrialChangeRepository",
    "CTRTrialDetailRepository",
    "CTRTrialDiseaseRepository",
    "CTRTrialEthicRepository",
    "CTRTrialInstitutionRepository",
    "CTRTrialInvestigatorRepository",
    "RegionCountryCodeRepository",
    "RegionDmfwMcaRepository",
    "RegionStandardFlatRepository",
    "RegionXzqhMcaRepository",
    "TrialsCompanyEventRepository",
    "TrialsDrugNameRepository",
    "TrialsEthicCommitteeApprovalRepository",
    "TrialsInstitutionProjectRepository",
    "TrialsInstitutionSimilarityRepository",
    "TrialsInvestigatorProjectRepository",
    "TrialCompanyRepository",
    "TrialDrugRepository",
    "TrialEthicCommitteeRepository",
    "TrialInstitutionRepository",
    "TrialInvestigatorRepository",
]
