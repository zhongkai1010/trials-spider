"""cfdi_institutions -- Repository

CFDI 机构表 CRUD,批量写入,地址信息查询,下载/更新状态管理

迁移自 ``apps/cfdi/database/cfdi_institutions.py``

"""

from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import update

from databse.models import CFDIInstitution
from databse.repositories.base import BaseRepository


class CFDIInstitutionsRepository(BaseRepository[CFDIInstitution]):
    model = CFDIInstitution

    def get_by_registration_number(self, reg: str) -> Optional[CFDIInstitution]:

        return self.get_or_none(registration_number=reg)

    def get_all_registration_numbers(self) -> List[str]:
        """查询所有备案号."""
        rows = (
            self.session.query(self.model.registration_number)
            .filter(
                self.model.registration_number.isnot(None),
                self.model.registration_number != "",
            )
            .all()
        )
        return [r[0] for r in rows if r[0]]

    def get_institution_address_info(self, registration_number: str) -> Optional[Dict[str, Any]]:
        """查询机构的地址和省市区信息.

        Returns:
            dict 含 address, province, city, district, is_manual, 不存在返回 None
        """
        inst = self.get_or_none(registration_number=registration_number)
        if not inst:
            return None
        return {
            "address": inst.address,
            "province": inst.province,
            "city": inst.city,
            "district": inst.district,
            "is_manual": int(getattr(inst, "is_manual") or 0),
        }

    def get_all_institutions_with_address(self) -> List[Dict[str, Any]]:
        """查询所有有地址的记录."""
        rows = (
            self.session.query(self.model)
            .filter(
                self.model.address.isnot(None),
                self.model.address != "",
            )
            .all()
        )
        return [
            {
                "registration_number": r.registration_number,
                "address": r.address,
            }
            for r in rows
        ]

    def update_institution_data(
        self,
        registration_number: str,
        data: Dict[str, Any],
    ) -> None:
        """更新机构的数据字段."""
        existing = self.get_or_none(registration_number=registration_number)
        if not existing:
            return
        updatable_fields = [
            "institution_name",
            "institution_level",
            "address",
            "other_address",
            "contact_person",
            "contact_info",
            "first_registration_time",
            "registration_time",
            "registration_status",
            "registered_specialty_and_principal_investigator",
            "supervision_inspection_info",
            "is_parsed",
        ]
        changed = False
        for field in updatable_fields:
            if field in data:
                setattr(existing, field, data[field])
                changed = True
        if changed:
            self.session.commit()

    def mark_deleted_by_registration_numbers(self, regs: List[str]) -> int:

        if not regs:
            return 0

        result = self.session.execute(
            update(self.model).where(self.model.registration_number.in_(regs)).values(is_deleted=1)
        )
        self.session.commit()
        return int(getattr(result, "rowcount", 0) or 0)

    def get_undownloaded_count(self) -> int:
        """查询未下载记录数."""
        return (
            self.session.query(self.model)
            .filter(
                self.model.is_download == 0,
                self.model.companyId.isnot(None),
                self.model.companyId != "",
                self.model.registration_number.like("%药临床机构备%"),
                (self.model.is_deleted.is_(None)) | (self.model.is_deleted != 1),
            )
            .count()
        )

    def get_undownloaded_data_medical_device(
        self, limit: Optional[int] = None, offset: int = 0
    ) -> List[Tuple[str, str]]:
        """查询未下载的医疗器械数据."""
        q = (
            self.session.query(self.model)
            .filter(
                self.model.is_download == 0,
                self.model.companyId.isnot(None),
                self.model.companyId != "",
                self.model.registration_number.like("%械临机构备%"),
                (self.model.is_deleted.is_(None)) | (self.model.is_deleted != 1),
            )
            .order_by(self.model.registration_number)
        )

        if limit is not None:
            q = q.limit(limit).offset(offset)
        elif offset > 0:
            q = q.offset(offset)
        rows = q.all()

        return [
            (
                str(getattr(r, "registration_number") or ""),
                str(getattr(r, "companyId") or ""),
            )
            for r in rows
        ]

    def update_download_status(self, reg: str, is_download: int = 1) -> None:

        self.session.execute(
            update(self.model).where(self.model.registration_number == reg).values(is_download=is_download)
        )

        self.session.commit()

    def reset_all_download_status(self, is_download: int = 0) -> int:

        result = self.session.execute(update(self.model).values(is_download=is_download))
        self.session.commit()
        return int(getattr(result, "rowcount", 0) or 0)

    def get_unupdated_count(self) -> int:
        """查询未更新记录数."""
        return (
            self.session.query(self.model)
            .filter(
                self.model.is_update == 0,
                self.model.is_deleted == 0,
                self.model.registration_number.like("%药临床机构备%"),
            )
            .count()
        )

    def get_unupdated_data_medical_device(self, limit: Optional[int] = None, offset: int = 0) -> List[Tuple[str, str]]:

        q = (
            self.session.query(self.model)
            .filter(
                self.model.is_update == 0,
                self.model.is_deleted == 0,
                self.model.registration_number.like("%械临机构备%"),
            )
            .order_by(self.model.registration_number)
        )
        if limit is not None:
            q = q.limit(limit).offset(offset)
        elif offset > 0:
            q = q.offset(offset)
        rows = q.all()
        return [
            (
                str(getattr(r, "registration_number") or ""),
                str(getattr(r, "companyId") or ""),
            )
            for r in rows
        ]

    def update_institution_is_update(self, reg: str, is_update: int = 1) -> None:

        self.session.execute(
            update(self.model).where(self.model.registration_number == reg).values(is_update=is_update)
        )
        self.session.commit()

    def update_institution_is_parsed(self, reg: str, is_parsed: int = 1) -> None:

        self.session.execute(
            update(self.model).where(self.model.registration_number == reg).values(is_parsed=is_parsed)
        )
        self.session.commit()

    def reset_all_institutions_is_update(self) -> int:
        """重置所有机构 is_update 为 0."""
        result = self.session.execute(update(self.model).values(is_update=0))
        self.session.commit()
        return int(getattr(result, "rowcount", 0) or 0)

    def get_parsed_institution_detail(self, reg: str) -> Optional[Dict[str, Any]]:
        """查询已解析机构详情."""
        inst = self.get_or_none(registration_number=reg, is_parsed=1)
        if not inst:
            return None
        return {
            "institution_name": inst.institution_name,
            "institution_level": inst.institution_level,
            "address": inst.address,
            "other_address": inst.other_address,
            "contact_person": inst.contact_person,
            "contact_info": inst.contact_info,
            "first_registration_time": inst.first_registration_time,
            "registration_time": inst.registration_time,
            "registration_status": inst.registration_status,
            "registered_specialty_and_principal_investigator": inst.registered_specialty_and_principal_investigator,
            "supervision_inspection_info": inst.supervision_inspection_info,
        }

    def count_all(self) -> int:
        """统计总记录数."""
        return super().count_all()

    def fetch_all(self) -> List[Dict[str, Any]]:
        """查询所有记录."""
        rows = self.session.query(self.model).order_by(self.model.id).all()
        columns = [
            "id",
            "companyId",
            "registration_number",
            "institution_name",
            "institution_level",
            "province",
            "city",
            "district",
            "address",
            "other_address",
            "contact_person",
            "contact_info",
            "first_registration_time",
            "registration_time",
            "registration_status",
            "registered_specialty_and_principal_investigator",
            "supervision_inspection_info",
            "is_update",
            "is_download",
            "is_manual",
            "is_deleted",
            "is_parsed",
            "created_at",
            "updated_at",
        ]
        return [{k: getattr(r, k, None) for k in columns} for r in rows]
