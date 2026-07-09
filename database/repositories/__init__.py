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
from .cde.cde_accept import CDEAcceptRepository
from .cde.cde_accept_review import CDEAcceptReviewRepository
from .cde.cde_breakthrough import CDEBreakthroughRepository
from .cde.cde_chemical_drug import CDEChemicalDrugRepository
from .cde.cde_communication import CDECommunicationRepository
from .cde.cde_conditional import CDEConditionalRepository
from .cde.cde_default import CDEDefaultRepository
from .cde.cde_market_drug import CDEMarketDrugRepository
from .cde.cde_material_api import CDEMaterialApiRepository
from .cde.cde_material_certificate import CDEMaterialCertificateRepository
from .cde.cde_material_package import CDEMaterialPackageRepository
from .cde.cde_priority import CDEPriorityRepository
from .cde.cde_problem import CDEProblemRepository
from .cde.cde_review_direct import CDEReviewDirectRepository
from .cde.cde_review_new import CDEReviewNewRepository
from .cde.cde_review_supplement import CDEReviewSupplementRepository
from .cde.cde_timeline_accept import CDETimelineAcceptRepository
from .cde.cde_timeline_company import CDETimelineCompanyRepository
from .cde.cde_trial import CDETrialRepository
from .cde_trial.cde_trial_change_log import CDETrialChangeLogRepository
from .cde_trial.cde_trial_drug import CDETrialDrugRepository
from .cde_trial.cde_trial_ethic import CDETrialEthicRepository
from .cde_trial.cde_trial_institution import CDETrialInstitutionRepository
from .cde_trial.cde_trial_institution_statistic import CDETrialInstitutionStatisticRepository
from .cde_trial.cde_trial_investigator import CDETrialInvestigatorRepository
from .cde_trial.cde_trial_investigator_statistic import CDETrialInvestigatorStatisticRepository
from .cde_trial.cde_trial_sponsor import CDETrialSponsorRepository
from .cde_trial.cde_trial_sponsor_statistic import CDETrialSponsorStatisticRepository
from .cfdi.cfdi_inspection import CFDIInspectionRepository
from .cfdi.cfdi_institution import CFDIInstitutionRepository
from .cfdi.cfdi_institution_change import CFDIInstitutionChangeRepository
from .cfdi.cfdi_investigator import CFDIInvestigatorRepository
from .cfdi.cfdi_specialty import CFDISpecialtyRepository
from .chictr.ctr_trial import CTRTrialRepository
from .chictr.ctr_trial_change import CTRTrialChangeRepository
from .chictr.ctr_trial_change_detail import CTRTrialChangeDetailRepository
from .chictr.ctr_trial_detail import CTRTrialDetailRepository
from .chictr.ctr_trial_disease import CTRTrialDiseaseRepository
from .chictr.ctr_trial_ethic import CTRTrialEthicRepository
from .chictr.ctr_trial_institution import CTRTrialInstitutionRepository
from .chictr.ctr_trial_investigator import CTRTrialInvestigatorRepository
from .company.trials_company import TrialCompanyRepository
from .company.trials_company_event import TrialsCompanyEventRepository
from .drug.trials_drug import TrialDrugRepository
from .drug.trials_drug_name import TrialsDrugNameRepository
from .ethic.trials_ethic_committee import TrialEthicCommitteeRepository
from .ethic.trials_ethic_committee_approval import TrialsEthicCommitteeApprovalRepository
from .institution.trials_institution import TrialInstitutionRepository
from .institution.trials_institution_project import TrialsInstitutionProjectRepository
from .institution.trials_institution_project_pending_statistic import TrialInstitutionProjectPendingStatisticRepository
from .institution.trials_institution_similarity import TrialsInstitutionSimilarityRepository
from .investigator.trials_investigator import TrialInvestigatorRepository
from .investigator.trials_investigator_project import TrialsInvestigatorProjectRepository
from .region.region_country_code import RegionCountryCodeRepository
from .region.region_dmfw_mca import RegionDmfwMcaRepository
from .region.region_standard_flat import RegionStandardFlatRepository
from .region.region_xzqh_mca import RegionXzqhMcaRepository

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
    "TrialInstitutionProjectPendingStatisticRepository",
    "TrialsInstitutionSimilarityRepository",
    "TrialsInvestigatorProjectRepository",
    "TrialCompanyRepository",
    "TrialDrugRepository",
    "TrialEthicCommitteeRepository",
    "TrialInstitutionRepository",
    "TrialInvestigatorRepository",
]
