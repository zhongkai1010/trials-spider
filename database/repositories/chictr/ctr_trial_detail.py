"""ctr_trial_detail -- Repository

ChiCTR 临床试验详情表 CRUD,解析状态管理,分页查询

迁移自 ``apps/chictr/database/trials_details.py``

"""

from typing import Any, Optional

from database.models import CTRTrialDetail
from database.repositories.base import BaseRepository

# 与 ctr_trial_detail 业务字段一致(不含 is_parsed)
_CTR_TRIALS_DETAILS_FIELDS: list[str] = [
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


class CTRTrialDetailRepository(BaseRepository[CTRTrialDetail]):
    model = CTRTrialDetail

    def fetch_range(self, offset: int, limit: int) -> list[dict[str, Any]]:
        """按 ``[offset, offset+limit)`` 区间分页查询已解析详情。

        Args:
            offset: 起始偏移量
            limit: 查询条数

        Returns:
            每行为伦理委员会相关字段的 dict。
        """
        rows = self.session.query(self.model).filter(self.model.is_parsed == 1).order_by(self.model.registration_number).offset(offset).limit(limit).all()
        return [
            {
                "registration_number": r.registration_number,
                "ethic_committee_name": r.ethic_committee_name,
                "ethic_committee_name_en": r.ethic_committee_name_en,
                "ethic_committee_approved": r.ethic_committee_approved,
                "ethic_committee_approved_en": r.ethic_committee_approved_en,
                "ethic_committee_no": r.ethic_committee_no,
                "ethic_committee_file": r.ethic_committee_file,
                "ethic_committee_approval_date": r.ethic_committee_approval_date,
                "ethic_committee_contact_name": r.ethic_committee_contact_name,
                "ethic_committee_contact_name_en": r.ethic_committee_contact_name_en,
                "ethic_committee_contact_address": r.ethic_committee_contact_address,
                "ethic_committee_contact_address_en": r.ethic_committee_contact_address_en,
                "ethic_committee_contact_phone": r.ethic_committee_contact_phone,
                "ethic_committee_contact_email": r.ethic_committee_contact_email,
            }
            for r in rows
        ]

    def exists_by_registration_number(self, reg: str) -> bool:
        """按登记号判断详情是否存在。"""
        return self.exists(registration_number=reg)

    def get_by_registration_number(self, reg: str) -> Optional[CTRTrialDetail]:
        """按登记号查询单条详情记录。"""
        return self.get_or_none(registration_number=reg)

    def count_parsed(self) -> int:
        """统计已解析记录数."""
        return self.session.query(self.model).filter(self.model.is_parsed == 1).count()

    def insert_or_replace(self, data: dict) -> bool:
        """插入一条详情记录, (registration_number) 重复则跳过.

        Returns:
            True=已插入, False=冲突跳过
        """
        registration_number = (data.get("registration_number") or "").strip()
        if not registration_number:
            raise ValueError("registration_number 不能为空")

        existing = self.get_or_none(registration_number=registration_number)
        if existing:
            return False

        kwargs = {"registration_number": registration_number, "is_parsed": 1}
        for f in _CTR_TRIALS_DETAILS_FIELDS:
            kwargs[f] = data.get(f, "") or ""
        self.session.add(self.model(**kwargs))
        self._finalize(commit=True)
        return True

    def batch_insert_or_replace(self, records: list[dict]) -> tuple[int, int]:
        """批量插入详情记录，按 registration_number upsert。

        已存在的记录会更新业务字段，不存在的记录会新增并标记 ``is_parsed=1``。

        Args:
            records: 每项为详情字段的 dict，必须含 ``registration_number``。

        Returns:
            ``(written, skipped)`` — written 为新增+更新行数，
            skipped 为登记号为空被跳过的行数。
        """
        valid_rows: list[dict[str, Any]] = []
        skipped = 0
        for data in records:
            registration_number = (data.get("registration_number") or "").strip()
            if not registration_number:
                skipped += 1
                continue
            row: dict[str, Any] = {
                "registration_number": registration_number,
                "is_parsed": 1,
            }
            for f in _CTR_TRIALS_DETAILS_FIELDS:
                row[f] = data.get(f, "") or ""
            valid_rows.append(row)
        if not valid_rows:
            return 0, skipped
        written, _ = self.batch_upsert(valid_rows, ["registration_number"])
        return written, skipped

    def update_is_parsed(self, registration_number: str, is_parsed: int = 1) -> None:
        """标记指定登记号的详情已解析。"""
        existing = self.get_or_none(registration_number=registration_number)
        if existing:
            setattr(existing, "is_parsed", is_parsed)
            self._finalize(commit=True)

    def reset_all_is_parsed(self) -> int:
        """将所有记录的 is_parsed 重置为 0。"""
        cnt = self.session.query(self.model).filter(self.model.is_parsed == 1).count()
        self.session.query(self.model).filter(self.model.is_parsed == 1).update({"is_parsed": 0})
        self._finalize(commit=True)
        return cnt

    def fetch_parsed_recruitment_range(self, limit: int, offset: int) -> list[tuple[str, str]]:
        """分页查询已解析的招募信息。"""
        rows = self.session.query(self.model).filter(self.model.is_parsed == 1).order_by(self.model.registration_number).offset(offset).limit(limit).all()
        return [
            (
                str(getattr(r, "registration_number") or ""),
                str(getattr(r, "recruitment_locations") or ""),
            )
            for r in rows
        ]

    def fetch_parsed_ethics_range(self, limit: int, offset: int) -> list[tuple[str, ...]]:
        """获取已解析详情中伦理委员会字段的分页数据。"""
        rows = self.session.query(self.model).filter(self.model.is_parsed == 1).order_by(self.model.registration_number).offset(offset).limit(limit).all()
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
            for r in rows
        ]

    def fetch_parsed_disease_range(self, limit: int, offset: int) -> list[tuple[str, ...]]:
        """获取已解析详情中目标疾病字段的分页数据。"""
        rows = self.session.query(self.model).filter(self.model.is_parsed == 1).order_by(self.model.registration_number).offset(offset).limit(limit).all()
        return [
            (
                str(getattr(r, "registration_number") or ""),
                str(getattr(r, "target_disease") or ""),
                str(getattr(r, "target_disease_en") or ""),
                str(getattr(r, "target_disease_code") or ""),
                str(getattr(r, "target_disease_code_en") or ""),
            )
            for r in rows
        ]

    def fetch_parsed_investigator_range(self, limit: int, offset: int) -> list[tuple[str, ...]]:
        """分页查询已解析的研究者信息。"""
        rows = self.session.query(self.model).filter(self.model.is_parsed == 1).order_by(self.model.registration_number).offset(offset).limit(limit).all()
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
            for r in rows
        ]
