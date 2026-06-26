"""ctr_trial_change_detail -- Repository

ChiCTR 变更详情表按 (registration_number, last_refreshed_date) 唯一 upsert

迁移自 ``apps/chictr/database/trials_change_details.py``

"""

from typing import Any

from sqlalchemy.exc import IntegrityError

from database.models import CTRTrialChangeDetail
from database.repositories.base import BaseRepository

# 与 ctr_trial_detail 业务字段一致(无 is_parsed)
_CTR_TRIALS_CHANGE_DETAILS_FIELDS: list[str] = [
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

_UNIQUE_KEYS = ["registration_number", "last_refreshed_date"]


class CTRTrialChangeDetailRepository(BaseRepository[CTRTrialChangeDetail]):
    model = CTRTrialChangeDetail

    def count_all(self) -> int:
        """统计变更详情总记录数。"""
        return self.session.query(self.model).count()

    def _ordered_rows(self, limit: int, offset: int) -> list[CTRTrialChangeDetail]:
        """按登记号、版本日期排序分页查询。"""
        return (
            self.session.query(self.model)
            .order_by(self.model.registration_number, self.model.last_refreshed_date)
            .offset(offset)
            .limit(limit)
            .all()
        )

    def fetch_recruitment_range(self, limit: int, offset: int) -> list[tuple[str, str]]:
        """分页查询招募机构 JSON 字段。"""
        return [
            (
                str(getattr(r, "registration_number") or ""),
                str(getattr(r, "recruitment_locations") or ""),
            )
            for r in self._ordered_rows(limit, offset)
        ]

    def fetch_ethics_range(self, limit: int, offset: int) -> list[tuple[str, ...]]:
        """分页查询伦理委员会相关字段。"""
        return [
            (
                str(getattr(r, "registration_number") or ""),
                str(getattr(r, "ethic_committee_name") or ""),
                str(getattr(r, "ethic_committee_name_en") or ""),
                str(getattr(r, "ethic_committee_approved") or ""),
                str(getattr(r, "ethic_committee_approved_en") or ""),
                str(getattr(r, "ethic_committee_no") or ""),
                str(getattr(r, "ethic_committee_file") or ""),
                str(getattr(r, "ethic_committee_approval_date") or ""),
                str(getattr(r, "ethic_committee_contact_name") or ""),
                str(getattr(r, "ethic_committee_contact_name_en") or ""),
                str(getattr(r, "ethic_committee_contact_address") or ""),
                str(getattr(r, "ethic_committee_contact_address_en") or ""),
                str(getattr(r, "ethic_committee_contact_phone") or ""),
                str(getattr(r, "ethic_committee_contact_email") or ""),
            )
            for r in self._ordered_rows(limit, offset)
        ]

    def fetch_disease_range(self, limit: int, offset: int) -> list[tuple[str, ...]]:
        """分页查询目标疾病相关字段。"""
        return [
            (
                str(getattr(r, "registration_number") or ""),
                str(getattr(r, "target_disease") or ""),
                str(getattr(r, "target_disease_en") or ""),
                str(getattr(r, "target_disease_code") or ""),
                str(getattr(r, "target_disease_code_en") or ""),
            )
            for r in self._ordered_rows(limit, offset)
        ]

    def fetch_investigator_range(self, limit: int, offset: int) -> list[tuple[str, ...]]:
        """分页查询研究负责人相关字段。"""
        return [
            (
                str(getattr(r, "registration_number") or ""),
                str(getattr(r, "study_leader") or ""),
                str(getattr(r, "study_leader_phone") or ""),
                str(getattr(r, "study_leader_fax") or ""),
                str(getattr(r, "study_leader_email") or ""),
                str(getattr(r, "study_leader_address") or ""),
                str(getattr(r, "leader_affiliation") or ""),
            )
            for r in self._ordered_rows(limit, offset)
        ]

    def list_by_registration_number(self, reg: str) -> list[CTRTrialChangeDetail]:
        """按登记号查询变更详情列表。"""
        return self.list_by(registration_number=reg, limit=-1)

    def exists_by_registration_number(self, reg: str) -> bool:
        """按登记号判断变更详情是否存在。"""
        return self.exists(registration_number=reg)

    @staticmethod
    def _row_from_data(data: dict) -> dict[str, Any]:
        """将解析结果转为可 upsert 的行字典。"""
        registration_number = (data.get("registration_number") or "").strip()
        if not registration_number:
            raise ValueError("registration_number 不能为空")

        kwargs: dict[str, Any] = {
            "registration_number": registration_number,
            "last_refreshed_date": str(data.get("last_refreshed_date") or ""),
        }
        for field in _CTR_TRIALS_CHANGE_DETAILS_FIELDS:
            if field == "last_refreshed_date":
                continue
            kwargs[field] = data.get(field, "") or ""
        return kwargs

    def insert_or_replace(self, data: dict) -> bool:
        """插入或更新变更详情。(registration_number, last_refreshed_date) 已存在则更新。

        Args:
            data: 包含所有字段的字典

        Returns:
            True=新增, False=已存在并已更新
        """
        kwargs = self._row_from_data(data)
        existing = self.get_or_none(
            registration_number=kwargs["registration_number"],
            last_refreshed_date=kwargs["last_refreshed_date"],
        )
        try:
            self.batch_upsert([kwargs], unique_keys=_UNIQUE_KEYS)
        except IntegrityError:
            self.session.rollback()
            self.batch_upsert([kwargs], unique_keys=_UNIQUE_KEYS)
        return existing is None

    def batch_insert_or_replace(self, records: list[dict]) -> tuple[int, int]:
        """批量插入或更新变更详情，按 (registration_number, last_refreshed_date) upsert。

        Args:
            records: 每项为变更详情字段的 dict，必须含 ``registration_number``。

        Returns:
            ``(written, skipped)`` — written 为新增+更新行数，
            skipped 为登记号为空被跳过的行数。
        """
        valid_rows: list[dict[str, Any]] = []
        skipped = 0
        for data in records:
            try:
                valid_rows.append(self._row_from_data(data))
            except ValueError:
                skipped += 1
                continue
        if not valid_rows:
            return 0, skipped
        try:
            written, _ = self.batch_upsert(valid_rows, unique_keys=_UNIQUE_KEYS)
        except IntegrityError:
            self.session.rollback()
            written, _ = self.batch_upsert(valid_rows, unique_keys=_UNIQUE_KEYS)
        return written, skipped
