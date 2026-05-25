"""databse/repositories — 数据访问层（Repository Pattern）

每个表一个文件，文件名与表名一致，提供 CRUD 及业务查询方法。

使用方式：

    from databse.base import init_db
    import databse.base as base
    from databse.repositories import CDETrialRepository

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
from .cfdi_inspections import CFDIInspectionsRepository
from .cfdi_institution_changes import CFDIInstitutionChangesRepository
from .cfdi_institutions import CFDIInstitutionsRepository
from .cfdi_investigators import CFDIInvestigatorsRepository
from .ctr_trials import CTRTrialsRepository
from .ctr_trials_change_details import CTRTrialsChangeDetailsRepository
from .ctr_trials_changes import CTRTrialsChangesRepository
from .ctr_trials_details import CTRTrialsDetailsRepository
from .ctr_trials_institutions import CTRTrialsInstitutionsRepository
from .ctr_trials_investigators import CTRTrialsInvestigatorsRepository
from .region_country_code import RegionCountryCodeRepository
from .region_dmfw_mca import RegionDmfwMcaRepository
from .region_standard_flat import RegionStandardFlatRepository
from .region_xzqh_mca import RegionXzqhMcaRepository
from .trials_institution_names import TrialsInstitutionNamesRepository
from .trials_institution_similarity import TrialsInstitutionSimilarityRepository
from .trials_investigator_names import TrialsInvestigatorNamesRepository
from .trials_standard_institutions import TrialsStandardInstitutionsRepository
from .trials_standard_investigators import TrialsStandardInvestigatorsRepository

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
    "CFDIInspectionsRepository",
    "CFDIInstitutionChangesRepository",
    "CFDIInstitutionsRepository",
    "CFDIInvestigatorsRepository",
    "CTRTrialsRepository",
    "CTRTrialsChangeDetailsRepository",
    "CTRTrialsChangesRepository",
    "CTRTrialsDetailsRepository",
    "CTRTrialsInstitutionsRepository",
    "CTRTrialsInvestigatorsRepository",
    "RegionCountryCodeRepository",
    "RegionDmfwMcaRepository",
    "RegionStandardFlatRepository",
    "RegionXzqhMcaRepository",
    "TrialsInstitutionNamesRepository",
    "TrialsInstitutionSimilarityRepository",
    "TrialsInvestigatorNamesRepository",
    "TrialsStandardInstitutionsRepository",
    "TrialsStandardInvestigatorsRepository",
]
