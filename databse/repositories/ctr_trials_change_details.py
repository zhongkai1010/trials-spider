"""ctr_trials_change_details -- Repository

ChiCTR 变更详情表按 (registration_number, last_refreshed_date) 唯一插入

迁移自 ``apps/chictr/database/trials_change_details.py``

"""

from typing import List

from databse.models import CTRTrialChangeDetail
from databse.repositories.base import BaseRepository

# 与 ctr_trials_details 业务字段一致(无 is_parsed)
_CTR_TRIALS_CHANGE_DETAILS_FIELDS: List[str] = [
    "last_refreshed_date",
    "registration_date",
    "registration_status",
    "registration_status_en",
    "public_title",
    "public_title_en",
    "english_acronym",
    "english_acronym_en",
    "scientific_title",
    "scientific_title_en",
    "study_subject_id",
    "applicant",
    "applicant_en",
    "study_leader",
    "study_leader_en",
    "applicant_phone",
    "study_leader_phone",
    "applicant_fax",
    "study_leader_fax",
    "applicant_email",
    "study_leader_email",
    "applicant_website",
    "study_leader_website",
    "applicant_address",
    "applicant_address_en",
    "study_leader_address",
    "study_leader_address_en",
    "applicant_postcode",
    "study_leader_postcode",
    "applicant_institution",
    "applicant_institution_en",
    "leader_affiliation",
    "leader_affiliation_en",
    "ethic_committee_approved",
    "ethic_committee_approved_en",
    "ethic_committee_no",
    "ethic_committee_file",
    "ethic_committee_name",
    "ethic_committee_name_en",
    "ethic_committee_approval_date",
    "ethic_committee_contact_name",
    "ethic_committee_contact_name_en",
    "ethic_committee_contact_address",
    "ethic_committee_contact_address_en",
    "ethic_committee_contact_phone",
    "ethic_committee_contact_email",
    "primary_sponsor",
    "primary_sponsor_en",
    "primary_sponsor_address",
    "primary_sponsor_address_en",
    "secondary_sponsor",
    "funding_source",
    "funding_source_en",
    "target_disease",
    "target_disease_en",
    "target_disease_code",
    "target_disease_code_en",
    "study_type",
    "study_type_en",
    "study_phase",
    "study_phase_en",
    "study_design",
    "study_design_en",
    "study_objectives",
    "study_objectives_en",
    "treatment_description",
    "treatment_description_en",
    "inclusion_criteria",
    "inclusion_criteria_en",
    "exclusion_criteria",
    "exclusion_criteria_en",
    "study_execution_start_time",
    "study_execution_end_time",
    "recruiting_start_time",
    "recruiting_end_time",
    "interventions",
    "recruitment_locations",
    "outcomes",
    "sample_collection",
    "recruiting_status",
    "recruiting_status_en",
    "participant_age",
    "gender",
    "randomization_method",
    "randomization_method_en",
    "result_publication",
    "blinding",
    "blinding_en",
    "final_results",
    "final_results_en",
    "ipd_sharing",
    "ipd_sharing_method",
    "ipd_sharing_method_en",
    "data_management",
    "data_management_en",
    "safety_committee",
    "safety_committee_en",
]


class CTRTrialsChangeDetailsRepository(BaseRepository[CTRTrialChangeDetail]):
    model = CTRTrialChangeDetail

    def list_by_registration_number(self, reg: str) -> List[CTRTrialChangeDetail]:

        return self.list_by(registration_number=reg, limit=-1)

    def exists_by_registration_number(self, reg: str) -> bool:

        return self.exists(registration_number=reg)

    def insert_or_replace(self, data: dict) -> bool:
        """插入一条变更详情记录, (registration_number, last_refreshed_date) 重复则跳过.

        Args:
            data: 包含所有字段的字典

        Returns:
            True=已插入, False=冲突跳过
        """
        registration_number = (data.get("registration_number") or "").strip()
        if not registration_number:
            raise ValueError("registration_number 不能为空")

        last_refreshed_date = str(data.get("last_refreshed_date") or "")
        existing = self.get_or_none(
            registration_number=registration_number,
            last_refreshed_date=last_refreshed_date,
        )

        if existing:
            return False

        kwargs = {"registration_number": registration_number}

        for f in _CTR_TRIALS_CHANGE_DETAILS_FIELDS:
            kwargs[f] = data.get(f, "") or ""

        self.session.add(self.model(**kwargs))

        self.session.commit()

        return True
