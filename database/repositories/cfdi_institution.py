"""cfdi_institution -- Repository

CFDI 机构表 CRUD, 查询

迁移自 ``apps/cfdi/database/cfdi_institution.py``
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func
from sqlalchemy import update

from common.address_region import parse_address_with_region_json
from common.address_types import RegionJson
from common.log import Logger
from database.models import CFDIInstitution, CFDIInvestigator
from database.repositories.base import BaseRepository
from database.utils import parse_sqlite_date

_API_INSERT_BATCH_SIZE = 500


def _institution_from_api_record(
    data: dict[str, Any],
    region_data: RegionJson | None,
) -> CFDIInstitution | None:
    """将 API 单条记录转为 ORM 实例；无备案号时返回 None。

    Args:
        data: API 返回的机构字典。
        region_data: 区域 address.json 数据，用于从 address 推算省市区。

    Returns:
        待插入的 ``CFDIInstitution``，或 None。
    """
    registration_number = (data.get("recordNo") or "").strip()
    if not registration_number:
        return None

    address = (data.get("address") or "").strip()
    province: str | None = None
    city: str | None = None
    district: str | None = None
    if region_data is not None and address:  # 有地址字典时推算省市区
        parsed_province, parsed_city, parsed_district = parse_address_with_region_json(
            address,
            region_data,
        )
        province = parsed_province or None
        city = parsed_city or None
        district = parsed_district or None

    cancellation_registration_time = None
    if "cancelRecordTime" in data:
        cancellation_registration_time = parse_sqlite_date(data.get("cancelRecordTime"))

    return CFDIInstitution(
        registration_number=registration_number,
        institution_name=(data.get("compName") or "").strip(),
        address=address,
        province=province,
        city=city,
        district=district,
        contact_person=(data.get("linkMan") or "").strip(),
        contact_info=(data.get("linkTel") or "").strip(),
        registration_status=str(data.get("recordStatus") or "").strip(),
        cancellation_registration_time=cancellation_registration_time,
        companyId=str(data.get("companyId") or "").strip(),
        is_download=0,
        is_parsed=0,
        is_manual=0,
        is_deleted=0,
        is_update=0,
    )


def _apply_api_auto_fields(
    existing: CFDIInstitution,
    source: CFDIInstitution,
    api_data: dict[str, Any],
) -> None:
    """将 API 列表字段回写到已有行（scraper 自动维护字段）。

    不修改 ``is_download``、``is_parsed``，保留详情下载与 HTML 解析流程写入的状态。

    Args:
        existing: 数据库中已有机构记录。
        source: 由 API 记录构造的待写入对象。
        api_data: API 原始单条记录，用于判断可选字段是否下发。
    """
    existing.institution_name = source.institution_name
    existing.address = source.address
    existing.province = source.province
    existing.city = source.city
    existing.district = source.district
    existing.contact_person = source.contact_person
    existing.contact_info = source.contact_info
    existing.registration_status = source.registration_status
    existing.companyId = source.companyId
    if "cancelRecordTime" in api_data:
        existing.cancellation_registration_time = parse_sqlite_date(api_data.get("cancelRecordTime"))


class CFDIInstitutionRepository(BaseRepository[CFDIInstitution]):
    model = CFDIInstitution

    def get_by_registration_number(self, reg: str) -> CFDIInstitution | None:
        """按注册号查询单条机构记录。"""
        return self.get_or_none(registration_number=reg)

    def get_all_registration_numbers(self) -> list[str]:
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

    def get_institution_address_info(self, registration_number: str) -> dict[str, Any] | None:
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

    def count_not_updated_not_deleted(self) -> int:
        """统计 is_update=0 且未删除的记录数."""
        return (
            self.session.query(self.model)
            .filter(
                self.model.is_update == 0,
                (self.model.is_deleted.is_(None)) | (self.model.is_deleted == 0),
            )
            .count()
        )

    def get_for_change_compare(self, registration_number: str) -> dict[str, Any] | None:
        """按备案号查询变更比较所需字段及 updated_at."""
        inst = self.get_or_none(registration_number=registration_number)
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
            "cancellation_registration_time": inst.cancellation_registration_time,
            "registration_status": inst.registration_status,
            "registered_specialty_and_principal_investigator": (inst.registered_specialty_and_principal_investigator),
            "supervision_inspection_info": inst.supervision_inspection_info,
            "updated_at": inst.updated_at,
        }

    def get_all_institutions_with_address(self) -> list[dict[str, Any]]:
        """查询所有有地址且非手动维护的记录."""
        rows = (
            self.session.query(self.model)
            .filter(
                self.model.address.isnot(None),
                self.model.address != "",
                (self.model.is_manual.is_(None)) | (self.model.is_manual != 1),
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
        data: dict[str, Any],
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
            "cancellation_registration_time",
            "registration_status",
            "registered_specialty_and_principal_investigator",
            "supervision_inspection_info",
            "is_download",
            "is_parsed",
        ]
        changed = False
        for field in updatable_fields:
            if field in data:
                setattr(existing, field, data[field])
                changed = True
        if changed:
            self._finalize(commit=True)

    def mark_deleted_by_registration_numbers(self, regs: list[str]) -> int:

        if not regs:
            return 0

        result = self.session.execute(update(self.model).where(self.model.registration_number.in_(regs)).values(is_deleted=1))
        self._finalize(commit=True)
        return int(getattr(result, "rowcount", 0) or 0)

    def batch_insert_from_api(
        self,
        data_list: list[dict[str, Any]],
        *,
        batch_size: int = _API_INSERT_BATCH_SIZE,
        logger: Logger | None = None,
        region_data: RegionJson | None = None,
    ) -> tuple[int, int, int, int]:
        """从 API 响应批量写入机构记录。

        处理流程：
        1. 备案号不存在时插入新记录（``is_download=0``、``is_parsed=0``）。
        2. 备案号已存在且 ``is_manual=0`` 时更新列表接口字段（含 ``companyId``、``cancelRecordTime``），不改 ``is_download``/``is_parsed``。
        3. 备案号已存在且 ``is_manual=1`` 时跳过，不覆盖人工维护数据。

        先按批提交新记录；单批失败时回退逐条写入，避免整页数据丢失。
        提供 ``region_data`` 时，会据 ``address`` 字段推算 ``province``/``city``/``district``。

        Args:
            data_list: API 返回的数据字典列表。
            batch_size: 每批提交条数。
            logger: 可选日志对象，用于记录失败批次与单条。
            region_data: 区域 address.json 数据，可选。

        Returns:
            ``(insert_count, update_count, skip_count, failed_count)``。
        """
        if not data_list:
            return 0, 0, 0, 0

        pending: list[CFDIInstitution] = []
        update_count = 0
        skip_count = 0
        failed_count = 0
        for data in data_list:
            institution = _institution_from_api_record(data, region_data)
            if institution is None:
                continue
            existing = self.get_or_none(registration_number=institution.registration_number)
            if existing is not None:
                # 人工维护记录不参与 API 列表字段覆盖
                if int(getattr(existing, "is_manual") or 0):
                    skip_count += 1
                    continue
                _apply_api_auto_fields(existing, institution, data)
                try:
                    self._finalize(commit=True)
                    update_count += 1
                except Exception:
                    self.session.rollback()
                    failed_count += 1
                    if logger is not None:
                        logger.warning(
                            "  单条更新失败 registration_number={}",
                            institution.registration_number,
                        )
                continue
            pending.append(institution)

        insert_count = 0
        effective_batch_size = max(1, batch_size)
        for start in range(0, len(pending), effective_batch_size):
            batch = pending[start : start + effective_batch_size]
            try:
                for institution in batch:
                    self.session.add(institution)
                self._finalize(commit=True)
                insert_count += len(batch)
            except Exception:
                self.session.rollback()
                if logger is not None:
                    logger.warning(
                        "  批次 [{}:{}] 写入失败，回退逐条重试",
                        start,
                        start + len(batch),
                    )
                for institution in batch:
                    try:
                        self.session.add(institution)
                        self._finalize(commit=True)
                        insert_count += 1
                    except Exception:
                        self.session.rollback()
                        failed_count += 1
                        if logger is not None:
                            logger.warning(
                                "  单条写入失败 registration_number={}",
                                institution.registration_number,
                            )
        return insert_count, update_count, skip_count, failed_count

    def get_undownloaded_count_drug(self) -> int:
        """查询药物机构未下载记录数."""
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

    def get_undownloaded_count_medical_device(self) -> int:
        """查询医疗器械机构未下载记录数."""
        return (
            self.session.query(self.model)
            .filter(
                self.model.is_download == 0,
                self.model.companyId.isnot(None),
                self.model.companyId != "",
                self.model.registration_number.like("%械临机构备%"),
                (self.model.is_deleted.is_(None)) | (self.model.is_deleted != 1),
            )
            .count()
        )

    def get_undownloaded_data_drug(self, limit: int | None = None, offset: int = 0) -> list[tuple[str, str]]:
        """查询未下载的药物机构数据."""
        q = (
            self.session.query(self.model)
            .filter(
                self.model.is_download == 0,
                self.model.companyId.isnot(None),
                self.model.companyId != "",
                self.model.registration_number.like("%药临床机构备%"),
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

    def get_undownloaded_data_medical_device(self, limit: int | None = None, offset: int = 0) -> list[tuple[str, str]]:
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

        self.session.execute(update(self.model).where(self.model.registration_number == reg).values(is_download=is_download))

        self._finalize(commit=True)

    def reset_all_download_status(self, is_download: int = 0) -> int:

        result = self.session.execute(update(self.model).values(is_download=is_download))
        self._finalize(commit=True)
        return int(getattr(result, "rowcount", 0) or 0)

    def get_unupdated_count_drug(self) -> int:
        """查询药物机构未更新记录数."""
        return (
            self.session.query(self.model)
            .filter(
                self.model.is_update == 0,
                (self.model.is_deleted.is_(None)) | (self.model.is_deleted != 1),
                self.model.companyId.isnot(None),
                self.model.companyId != "",
                self.model.registration_number.like("%药临床机构备%"),
            )
            .count()
        )

    def get_unupdated_count_medical_device(self) -> int:
        """查询医疗器械机构未更新记录数."""
        return (
            self.session.query(self.model)
            .filter(
                self.model.is_update == 0,
                (self.model.is_deleted.is_(None)) | (self.model.is_deleted != 1),
                self.model.companyId.isnot(None),
                self.model.companyId != "",
                self.model.registration_number.like("%械临机构备%"),
            )
            .count()
        )

    def get_unupdated_data_drug(self, limit: int | None = None, offset: int = 0) -> list[tuple[str, str]]:
        """查询未更新的药物机构数据."""
        q = (
            self.session.query(self.model)
            .filter(
                self.model.is_update == 0,
                (self.model.is_deleted.is_(None)) | (self.model.is_deleted != 1),
                self.model.companyId.isnot(None),
                self.model.companyId != "",
                self.model.registration_number.like("%药临床机构备%"),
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

    def get_unupdated_data_medical_device(self, limit: int | None = None, offset: int = 0) -> list[tuple[str, str]]:

        q = (
            self.session.query(self.model)
            .filter(
                self.model.is_update == 0,
                (self.model.is_deleted.is_(None)) | (self.model.is_deleted != 1),
                self.model.companyId.isnot(None),
                self.model.companyId != "",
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
        """更新机构 is_update 标志。"""
        self.session.execute(update(self.model).where(self.model.registration_number == reg).values(is_update=is_update))
        self._finalize(commit=True)

    def update_institution_is_parsed(self, reg: str, is_parsed: int = 1) -> None:
        """更新机构 is_parsed 标志。"""
        self.session.execute(update(self.model).where(self.model.registration_number == reg).values(is_parsed=is_parsed))
        self._finalize(commit=True)

    def update_institution_extract_counts(
        self,
        reg: str,
        *,
        specialty_count: int,
        investigator_count: int,
    ) -> None:
        """更新机构解析后的专业总数与研究者总数。"""
        self.session.execute(
            update(self.model)
            .where(self.model.registration_number == reg)
            .values(
                specialty_count=specialty_count,
                investigator_count=investigator_count,
            )
        )
        self._finalize(commit=True)

    def count_institutions_for_statistics(self) -> int:
        """统计需要刷新专业/研究者数量的机构总数。

        Returns:
            机构总数。
        """
        return (
            self.session.query(self.model)
            .filter(
                self.model.registration_number.isnot(None),
                self.model.registration_number != "",
            )
            .count()
        )

    def refresh_all_institution_extract_counts(self) -> int:
        """按 cfdi_investigator 明细重算机构专业数与研究者数。

        Returns:
            更新的机构行数。
        """
        stats_rows = (
            self.session.query(
                CFDIInvestigator.registration_number,
                func.count(func.distinct(CFDIInvestigator.specialty_name)).label("specialty_count"),
                func.count(CFDIInvestigator.id).label("investigator_count"),
            )
            .filter(
                CFDIInvestigator.registration_number.isnot(None),
                CFDIInvestigator.registration_number != "",
            )
            .group_by(CFDIInvestigator.registration_number)
            .all()
        )
        stats_by_reg = {
            row.registration_number: (
                row.specialty_count or 0,
                row.investigator_count or 0,
            )
            for row in stats_rows
        }
        institutions = (
            self.session.query(self.model)
            .filter(
                self.model.registration_number.isnot(None),
                self.model.registration_number != "",
            )
            .all()
        )
        updated_count = 0
        # 按备案号将明细统计结果回写到机构主表
        for institution in institutions:
            reg = institution.registration_number or ""
            specialty_count, investigator_count = stats_by_reg.get(reg, (0, 0))
            institution.specialty_count = specialty_count
            institution.investigator_count = investigator_count
            updated_count += 1
        self._finalize(commit=True)
        return updated_count

    def reset_all_institutions_is_update(self) -> int:
        """重置所有未删除机构的 is_update、is_parsed 为 0."""
        result = self.session.execute(update(self.model).where((self.model.is_deleted.is_(None)) | (self.model.is_deleted != 1)).values(is_update=0, is_parsed=0))
        self._finalize(commit=True)
        return int(getattr(result, "rowcount", 0) or 0)

    def count_unupdated_not_deleted(self) -> int:
        """统计 is_update=0 且未删除的记录数 (与 count_not_updated_not_deleted 相同)."""
        return self.count_not_updated_not_deleted()

    def list_without_province(self) -> list[dict[str, Any]]:
        """查询 province 为空且已解析、非手动的机构地址记录."""
        rows = (
            self.session.query(self.model)
            .filter(
                (self.model.province.is_(None)) | (self.model.province == ""),
                self.model.institution_name.isnot(None),
                self.model.institution_name != "",
                self.model.address.isnot(None),
                self.model.address != "",
                (self.model.is_manual.is_(None)) | (self.model.is_manual != 1),
                self.model.is_parsed == 1,
            )
            .all()
        )
        return [
            {
                "registration_number": r.registration_number,
                "institution_name": r.institution_name,
                "address": r.address,
                "other_address": r.other_address,
            }
            for r in rows
        ]

    def list_without_city_or_district(self) -> list[dict[str, Any]]:
        """查询省/市/区任一为空且非手动的机构地址记录."""
        rows = (
            self.session.query(self.model)
            .filter(
                (
                    (self.model.province.is_(None))
                    | (self.model.province == "")
                    | (self.model.city.is_(None))
                    | (self.model.city == "")
                    | (self.model.district.is_(None))
                    | (self.model.district == "")
                ),
                self.model.address.isnot(None),
                self.model.address != "",
                (self.model.is_manual.is_(None)) | (self.model.is_manual != 1),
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

    def update_province_city_district(
        self,
        registration_number: str,
        province: str,
        city: str,
        district: str,
        *,
        is_manual: int | None = None,
    ) -> None:
        """更新机构省市区；可选设置 is_manual."""
        inst = self.get_or_none(registration_number=registration_number)
        if not inst:
            return
        inst.province = province or ""  # pyrefly: ignore
        inst.city = city or ""  # pyrefly: ignore
        inst.district = district or ""  # pyrefly: ignore
        if is_manual is not None:
            inst.is_manual = is_manual  # pyrefly: ignore
        self._finalize(commit=True)

    def get_parsed_institution_detail(self, reg: str) -> dict[str, Any] | None:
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
            "cancellation_registration_time": inst.cancellation_registration_time,
            "registration_status": inst.registration_status,
            "registered_specialty_and_principal_investigator": inst.registered_specialty_and_principal_investigator,
            "supervision_inspection_info": inst.supervision_inspection_info,
        }

    def count_all(self) -> int:
        """统计总记录数."""
        return super().count_all()

    def fetch_all(self) -> list[dict[str, Any]]:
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
            "cancellation_registration_time",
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
