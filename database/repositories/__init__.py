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
from .cde_consultation import CDEConsultationRepository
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
from .cde_trial import CDETrialRepository
from .cde_trial_change_log import CDETrialChangeLogRepository
from .cde_trial_drug import CDETrialDrugRepository
from .cde_trial_ethic import CDETrialEthicRepository
from .cde_trial_institution import CDETrialInstitutionRepository
from .cde_trial_investigator import CDETrialInvestigatorRepository
from .cde_trial_sponsor import CDETrialSponsorRepository
from .cde_trial_statistic import CDETrialStatisticRepository
from .cfdi_inspection import CFDIInspectionRepository
from .cfdi_institution import CFDIInstitutionRepository
from .cfdi_institution_change import CFDIInstitutionChangeRepository
from .cfdi_investigator import CFDIInvestigatorRepository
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
from .trials_company_name import TrialsCompanyNameRepository
from .trials_drug_name import TrialsDrugNameRepository
from .trials_ethic_committee_approval import TrialsEthicCommitteeApprovalRepository
from .trials_institution_name import TrialsInstitutionNameRepository
from .trials_institution_similarity import TrialsInstitutionSimilarityRepository
from .trials_investigator_name import TrialsInvestigatorNameRepository
from .trials_standard_company import TrialStandardCompanyRepository
from .trials_standard_drug import TrialStandardDrugRepository
from .trials_standard_ethic_committee import TrialStandardEthicCommitteeRepository
from .trials_standard_institution import TrialsStandardInstitutionRepository
from .trials_standard_investigator import TrialsStandardInvestigatorRepository

__all__ = [
    "BaseRepository",
    "CDEAcceptRepository",
    "CDEAcceptReviewRepository",
    "CDEBreakthroughRepository",
    "CDEChemicalDrugRepository",
    "CDECommunicationRepository",
    "CDEConsultationRepository",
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
    "CDETrialRepository",
    "CDETrialChangeLogRepository",
    "CDETrialDrugRepository",
    "CDETrialEthicRepository",
    "CDETrialInstitutionRepository",
    "CDETrialInvestigatorRepository",
    "CDETrialSponsorRepository",
    "CDETrialStatisticRepository",
    "CFDIInspectionRepository",
    "CFDIInstitutionChangeRepository",
    "CFDIInstitutionRepository",
    "CFDIInvestigatorRepository",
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
    "TrialsCompanyNameRepository",
    "TrialsDrugNameRepository",
    "TrialsEthicCommitteeApprovalRepository",
    "TrialsInstitutionNameRepository",
    "TrialsInstitutionSimilarityRepository",
    "TrialsInvestigatorNameRepository",
    "TrialStandardCompanyRepository",
    "TrialStandardDrugRepository",
    "TrialStandardEthicCommitteeRepository",
    "TrialsStandardInstitutionRepository",
    "TrialsStandardInvestigatorRepository",
]
