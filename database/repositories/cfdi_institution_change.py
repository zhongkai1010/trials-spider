"""cfdi_institution_change -- Repository

CFDI 机构变更记录表 CRUD, 查询

迁移自 ``apps/cfdi/database/cfdi_institution_change.py``

"""

from typing import Any

from database.models import CFDIInstitutionChange
from database.repositories.base import BaseRepository


class CFDIInstitutionChangeRepository(BaseRepository[CFDIInstitutionChange]):
    model = CFDIInstitutionChange

    def exists_by_keys(self, reg: str, source_time: str, compare_time: str) -> bool:
        """按关键字段判断变更记录是否存在。"""
        return self.exists(registration_number=reg, source_time=source_time, compare_time=compare_time)

    def list_all_changes(self) -> list[CFDIInstitutionChange]:
        """查询全部机构变更记录，按 id 升序。"""
        from sqlalchemy import select

        stmt = select(CFDIInstitutionChange).order_by(CFDIInstitutionChange.id.asc())
        # 查询全部变更记录供批量刷新时间字段
        result = self.session.execute(stmt)
        return list(result.scalars().all())

    def update_change_times(
        self,
        row_id: int,
        *,
        source_time: object,
        compare_time: object,
        registration_time_old: object,
        registration_time_new: object,
    ) -> None:
        """按主键更新备案时间相关字段，不提交事务。"""
        existing = self.get_by_id(row_id)
        # 记录不存在时跳过
        if existing is None:
            return
        existing.source_time = source_time  # type: ignore[assignment]
        existing.compare_time = compare_time  # type: ignore[assignment]
        existing.registration_time_old = registration_time_old  # type: ignore[assignment]
        existing.registration_time_new = registration_time_new  # type: ignore[assignment]
        self.session.add(existing)

    def delete_change_by_id(self, row_id: int) -> None:
        """按主键物理删除变更记录，不提交事务。"""
        existing = self.get_by_id(row_id)
        # 记录不存在时跳过
        if existing is None:
            return
        self.session.delete(existing)

    def upsert_record(self, row: dict[str, Any]) -> None:
        rn = (row.get("registration_number") or "").strip()
        st = row.get("source_time") or ""
        ct = row.get("compare_time") or ""
        if not rn:
            return

        # 映射所有字段
        field_map = {
            "original_path_file": "original_path_file",
            "compare_path_file": "compare_path_file",
            "institution_name_old": "institution_name_old",
            "institution_name_new": "institution_name_new",
            "institution_level_old": "institution_level_old",
            "institution_level_new": "institution_level_new",
            "address_old": "address_old",
            "address_new": "address_new",
            "other_address_old": "other_address_old",
            "other_address_new": "other_address_new",
            "contact_person_old": "contact_person_old",
            "contact_person_new": "contact_person_new",
            "contact_info_old": "contact_info_old",
            "contact_info_new": "contact_info_new",
            "first_registration_time_old": "first_registration_time_old",
            "first_registration_time_new": "first_registration_time_new",
            "registration_time_old": "registration_time_old",
            "registration_time_new": "registration_time_new",
            "registration_status_old": "registration_status_old",
            "registration_status_new": "registration_status_new",
            "registered_specialty_and_principal_investigator_old": ("registered_specialty_and_principal_investigator_old"),
            "registered_specialty_and_principal_investigator_new": ("registered_specialty_and_principal_investigator_new"),
            "supervision_inspection_info_old": "supervision_inspection_info_old",
            "supervision_inspection_info_new": "supervision_inspection_info_new",
        }

        existing = self.get_or_none(registration_number=rn, source_time=st, compare_time=ct)
        if existing:
            for model_key in field_map.values():
                val = row.get(model_key)
                if val is not None:
                    setattr(existing, model_key, val)
            self._finalize(commit=True)
        else:
            kwargs = {"registration_number": rn, "source_time": st, "compare_time": ct}
            for model_key in field_map.values():
                val = row.get(model_key)
                if val is not None:
                    kwargs[model_key] = val
            self.session.add(self.model(**kwargs))
            self._finalize(commit=True)
