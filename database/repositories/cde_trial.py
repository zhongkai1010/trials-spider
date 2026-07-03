"""cde_trial -- Repository

临床试验主表 CRUD,批量 upsert,分页查询及比对查询

迁移自 ``apps/cde_trial/database/cde_trial.py``

"""

from typing import Any, Optional

from sqlalchemy import update

from database.models import CDETrial
from database.repositories.base import BaseRepository, _IN_QUERY_CHUNK, _chunked

# cde_trial 表:插入/更新使用的字段名列表(不含 registration_number)
_CDE_TRIALS_DATA_FIELDS: list[str] = [
    "first_public_info_date",
    "related_registration_number",
    "drug_name",
    "former_name",
    "drug_type",
    "acceptance_number",
    "indication",
    "professional_title",
    "popular_title",
    "trial_protocol_number",
    "latest_protocol_version",
    "version_date",
    "combined_medication",
    "applicant_name",
    "contact_name",
    "contact_landline",
    "contact_mobile",
    "contact_email",
    "contact_address",
    "contact_zip_code",
    "trial_purpose",
    "trial_classification",
    "trial_phase",
    "design_type",
    "randomization",
    "blinding",
    "trial_scope",
    "age",
    "gender",
    "healthy_volunteers",
    "inclusion_criteria",
    "exclusion_criteria",
    "test_drug",
    "control_drug",
    "primary_endpoints",
    "secondary_endpoints",
    "data_monitoring_committee",
    "insurance_for_subjects",
    "principal_investigator_info",
    "participating_institutions_info",
    "ethics_committee_info",
    "trial_status",
    "trial_status_desc",
    "target_enrollment_domestic",
    "target_enrollment_foreign",
    "current_enrollment_domestic",
    "current_enrollment_foreign",
    "total_actual_enrollment_domestic",
    "total_actual_enrollment_foreign",
    "target_enrollment",
    "current_enrollment",
    "total_actual_enrollment",
    "first_consent_date_domestic",
    "first_consent_date_foreign",
    "first_enrollment_date_domestic",
    "first_enrollment_date_foreign",
    "completion_date_domestic",
    "completion_date_foreign",
    "clinical_trial_results_summary",
]

# cde_trials 表:整型字段名集合
_CDE_TRIALS_INT_FIELDS: frozenset[str] = frozenset(
    {
        "target_enrollment_domestic",
        "target_enrollment_foreign",
        "current_enrollment_domestic",
        "current_enrollment_foreign",
        "total_actual_enrollment_domestic",
        "total_actual_enrollment_foreign",
    }
)

# 与 utils.compare.COMPARE_FIELDS 对齐,用于按注册号查询以与 HTML 解析结果比对
_CDE_TRIALS_COMPARE_FIELDS: list[str] = [
    "related_registration_number",
    "former_name",
    "popular_title",
    "latest_protocol_version",
    "version_date",
    "contact_name",
    "contact_landline",
    "contact_mobile",
    "contact_email",
    "contact_address",
    "contact_zip_code",
    "inclusion_criteria",
    "exclusion_criteria",
    "insurance_for_subjects",
    "principal_investigator_info",
    "participating_institutions_info",
    "trial_status",
    "current_enrollment_domestic",
    "current_enrollment_foreign",
]


class CDETrialRepository(BaseRepository[CDETrial]):
    model = CDETrial

    def count_parsed(self) -> int:
        """统计已解析记录数."""
        return self.session.query(self.model).filter(self.model.is_parsed == 1).count()

    def reset_all_is_parsed(self) -> int:
        """将全部记录的 is_parsed 置为 0，返回更新前 is_parsed=1 的记录数."""
        cnt = self.session.query(self.model).filter(self.model.is_parsed == 1).count()
        self.session.execute(update(self.model).values(is_parsed=0))
        self._finalize(commit=True)
        return cnt

    def count_delete_status_zero(self) -> int:
        """统计 delete_status=0（待确认注销状态）的记录数."""
        return self.count(delete_status=0)

    def list_registration_numbers_delete_status_zero(self) -> list[str]:
        """按登记号排序返回 delete_status=0 的全部登记号."""
        rows = self.session.query(self.model.registration_number).filter(self.model.delete_status == 0).order_by(self.model.registration_number).all()
        return [(r[0] or "").strip() for r in rows if (r[0] or "").strip()]

    def list_all_registration_numbers(self) -> list[str]:
        """按登记号排序返回 cde_trial 表全部登记号."""
        rows = self.session.query(self.model.registration_number).order_by(self.model.registration_number).all()
        return [(r[0] or "").strip() for r in rows if (r[0] or "").strip()]

    def fetch_for_compare(
        self,
        registration_number: str,
    ) -> Optional[tuple[dict[str, Any], str]]:
        rn = (registration_number or "").strip()

        if not rn:
            return None
        trial = self.get_or_none(registration_number=rn, is_parsed=1)
        if not trial:
            return None
        updated_at = str(trial.updated_at or "")[:10] if trial.updated_at is not None else ""
        old_data = {k: getattr(trial, k, None) for k in _CDE_TRIALS_COMPARE_FIELDS}
        return (old_data, updated_at)

    def fetch_parsed_range(
        self,
        offset: int,
        limit: int,
        columns: Optional[list[str]] = None,
    ) -> list[dict[str, Any]]:
        """分页查询已解析记录(is_parsed=1),返回指定列的字典列表.

        Args:
            offset: 偏移量
            limit: 返回条数上限
            columns: 要返回的列名列表, None 时使用默认联系人相关字段

        Returns:
            字典列表
        """
        if columns is None:
            columns = [
                "registration_number",
                "applicant_name",
                "contact_name",
                "contact_landline",
                "contact_mobile",
                "contact_email",
                "contact_address",
                "contact_zip_code",
                "principal_investigator_info",
                "participating_institutions_info",
            ]
        rows = self.session.query(self.model).filter(self.model.is_parsed == 1).order_by(self.model.registration_number).offset(offset).limit(limit).all()

        return [{k: getattr(r, k, None) for k in columns} for r in rows]

    def fetch_drug_source_range(self, offset: int, limit: int) -> list[dict[str, Any]]:
        """分页查询临床试验数据, 按 registration_number 排序."""
        return self.fetch_parsed_range(offset, limit)

    def update_delete_status(self, reg: str, status: int, *, commit: bool = True) -> None:
        """更新删除状态.

        Args:
            reg: 登记号。
            status: 1=存在，2=已删除/不存在。
            commit: 是否立即提交；批量写入时传 ``False`` 由外层统一 commit。
        """
        rn = (reg or "").strip()
        if not rn:
            return
        self.session.execute(update(self.model).where(self.model.registration_number == rn).values(delete_status=status))
        if commit:
            self._finalize(commit=True)

    def bulk_update_delete_status(
        self,
        registration_numbers: list[str],
        status: int,
        *,
        commit: bool = True,
    ) -> int:
        """按登记号列表批量更新 delete_status（IN 分片，避免 SQLite 变量上限）。

        Args:
            registration_numbers: 待更新的登记号列表。
            status: 1=存在，2=已删除/不存在。
            commit: 是否立即提交。

        Returns:
            实际纳入更新的登记号个数（去重后）。
        """
        regs = sorted({(r or "").strip() for r in registration_numbers if (r or "").strip()})
        if not regs:
            return 0
        for chunk in _chunked(regs, _IN_QUERY_CHUNK):
            self.session.execute(
                update(self.model)
                .where(self.model.registration_number.in_(chunk))
                .values(delete_status=status),
            )
        self._finalize(commit=commit)
        return len(regs)

    def upsert_detail(self, data: dict[str, Any]) -> CDETrial:
        """插入或更新一条临床试验详情.

        Returns:
            CDETrial 实例
        """
        rn = (data.get("registration_number") or "").strip()
        if not rn:
            raise ValueError("registration_number 不能为空")
        existing = self.get_or_none(registration_number=rn)
        if existing:
            for f in _CDE_TRIALS_DATA_FIELDS:
                if f in data:
                    v = data[f]
                    setattr(existing, f, v if f in _CDE_TRIALS_INT_FIELDS else (v or ""))
            setattr(existing, "is_parsed", 1)
            self._finalize(commit=True)
            return existing
        else:
            kwargs = {"registration_number": rn, "is_parsed": 1}
            for f in _CDE_TRIALS_DATA_FIELDS:
                v = data.get(f)
                kwargs[f] = v if f in _CDE_TRIALS_INT_FIELDS else (v or "")
            self.session.add(self.model(**kwargs))
            self._finalize(commit=True)
            result = self.get_or_none(registration_number=rn)
            assert result is not None
            return result

    def upsert_batch(self, data_list: list[dict]) -> None:

        if not data_list:
            return
        for data in data_list:
            rn = (data.get("registration_number") or "").strip()
            if not rn:
                continue
            existing = self.get_or_none(registration_number=rn)
            if existing:
                for f in _CDE_TRIALS_DATA_FIELDS:
                    if f in data:
                        v = data[f]
                        setattr(existing, f, v if f in _CDE_TRIALS_INT_FIELDS else (v or ""))
                setattr(existing, "is_parsed", 1)
            else:
                kwargs = {"registration_number": rn, "is_parsed": 1}
                for f in _CDE_TRIALS_DATA_FIELDS:
                    v = data.get(f)
                    kwargs[f] = v if f in _CDE_TRIALS_INT_FIELDS else (v or "")
                self.session.add(self.model(**kwargs))
        self._finalize(commit=True)
