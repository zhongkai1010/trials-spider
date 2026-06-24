"""trials_investigator -- Repository

标准研究者表 CRUD,查询,机构名称同步

迁移自 ``apps/investigator/database/trials_investigator.py``

"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.exc import IntegrityError

from database.models import TrialInvestigator
from database.repositories.base import BaseRepository


class TrialInvestigatorRepository(BaseRepository[TrialInvestigator]):
    model = TrialInvestigator

    def get_by_name(self, name: str) -> TrialInvestigator | None:
        """按姓名查询研究者记录。"""
        return self.get_or_none(name=name)

    def exists_by_name_and_institution(self, *, name: str, institution_name: str) -> bool:
        """按姓名和机构判断研究者是否存在。"""
        return self.exists(
            name=(name or "").strip(),
            institution_name=(institution_name or "").strip(),
        )

    def _get_by_name_and_institution(self, name: str, institution_name: str) -> TrialInvestigator | None:
        """按唯一键查询，包含当前 session 中尚未 flush 的新增对象。"""
        n = (name or "").strip()
        ins = (institution_name or "").strip()
        for obj in self.session.new:
            if not isinstance(obj, self.model):
                continue
            if (getattr(obj, "name", "") or "").strip() == n and (getattr(obj, "institution_name", "") or "").strip() == ins:
                return obj
        return self.get_or_none(name=n, institution_name=ins)

    @staticmethod
    def _merge_specialty_name(existing: str | None, incoming: str | None) -> str | None:
        """合并专业 JSON 数组，去重后排序。"""
        if not incoming:
            return existing
        if not existing:
            return incoming

        def _to_set(raw: str) -> set[str]:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                return {raw.strip()} if raw.strip() else set()
            if not isinstance(parsed, list):
                return {str(parsed).strip()} if str(parsed).strip() else set()
            return {str(item).strip() for item in parsed if str(item).strip()}

        merged = sorted(_to_set(existing) | _to_set(incoming))
        return json.dumps(merged, ensure_ascii=False) if merged else None

    def _apply_update_fields(
        self,
        existing: TrialInvestigator,
        *,
        clean_name: str | None,
        institution_clean_name: str | None,
        specialty_name: str | None,
        country: str | None,
        province: str | None,
        city: str | None,
        district: str | None,
        address: str | None,
        source: str | None,
        registration_time: str | None,
    ) -> None:
        """将非空字段写入已有记录，专业名做 JSON 合并。"""
        if clean_name is not None:
            setattr(existing, "clean_name", clean_name)
        if institution_clean_name is not None:
            setattr(existing, "institution_clean_name", institution_clean_name)
        if specialty_name is not None:
            setattr(
                existing,
                "specialty_name",
                self._merge_specialty_name(getattr(existing, "specialty_name", None), specialty_name),
            )
        if country is not None:
            setattr(existing, "country", country)
        if province is not None:
            setattr(existing, "province", province)
        if city is not None:
            setattr(existing, "city", city)
        if district is not None:
            setattr(existing, "district", district)
        if address is not None:
            setattr(existing, "address", address)
        if source is not None:
            setattr(existing, "source", source)
        if registration_time is not None:
            setattr(existing, "registration_time", registration_time)

    def upsert_record(
        self,
        *,
        name: str,
        institution_name: str,
        clean_name: str | None = None,
        institution_clean_name: str | None = None,
        specialty_name: str | None = None,
        country: str | None = None,
        province: str | None = None,
        city: str | None = None,
        district: str | None = None,
        address: str | None = None,
        source: str | None = None,
        registration_time: str | None = None,
        is_manual: int = 0,
        commit: bool = True,
    ) -> str:
        """按 (name, institution_name) upsert.

        is_manual=1 时不被覆盖.

        Returns:
            inserted | updated | skipped
        """
        n = (name or "").strip()
        ins = (institution_name or "").strip()
        if not n:
            return "skipped"

        def _write() -> str:
            existing = self._get_by_name_and_institution(n, ins)
            if existing:
                if int(getattr(existing, "is_manual") or 0):
                    return "skipped"
                self._apply_update_fields(
                    existing,
                    clean_name=clean_name,
                    institution_clean_name=institution_clean_name,
                    specialty_name=specialty_name,
                    country=country,
                    province=province,
                    city=city,
                    district=district,
                    address=address,
                    source=source,
                    registration_time=registration_time,
                )
                if commit:
                    self._finalize(commit=True)
                return "updated"

            self.session.add(
                self.model(
                    name=n,
                    clean_name=clean_name,
                    institution_name=ins,
                    institution_clean_name=institution_clean_name,
                    specialty_name=specialty_name,
                    country=country,
                    province=province,
                    city=city,
                    district=district,
                    address=address,
                    source=source,
                    registration_time=registration_time,
                    is_manual=1 if is_manual == 1 else 0,
                )
            )
            if commit:
                self._finalize(commit=True)
            return "inserted"

        try:
            return _write()
        except IntegrityError:
            if not commit:
                raise
            self.session.rollback()
            existing = self.get_or_none(name=n, institution_name=ins)
            if not existing:
                raise
            if int(getattr(existing, "is_manual") or 0):
                return "skipped"
            self._apply_update_fields(
                existing,
                clean_name=clean_name,
                institution_clean_name=institution_clean_name,
                specialty_name=specialty_name,
                country=country,
                province=province,
                city=city,
                district=district,
                address=address,
                source=source,
                registration_time=registration_time,
            )
            self._finalize(commit=True)
            return "updated"

    def count_all_for_institution_name_sync(self) -> int:
        """统计待同步机构名称的记录数."""
        return self.count_all()

    def fetch_all_for_institution_name_sync(self) -> list[dict[str, Any]]:
        """查询所有待同步机构名称的研究者记录。"""
        rows = self.session.query(self.model).order_by(self.model.id).all()
        return [
            {
                "id": r.id,
                "name": r.name,
                "clean_name": r.clean_name,
                "institution_name": r.institution_name,
                "institution_clean_name": r.institution_clean_name,
                "country": r.country,
                "province": r.province,
                "city": r.city,
                "district": r.district,
                "address": r.address,
                "is_manual": r.is_manual,
            }
            for r in rows
        ]

    def update_institution_by_id(
        self,
        *,
        row_id: int,
        clean_name: str | None = None,
        institution_clean_name: str | None = None,
        country: str | None = None,
        province: str | None = None,
        city: str | None = None,
        district: str | None = None,
        address: str | None = None,
    ) -> bool:
        """按主键更新机构相关字段(仅 is_manual=0)."""
        inst = self.session.get(self.model, row_id)
        if not inst:
            return False
        if int(getattr(inst, "is_manual") or 0):
            return False
        if clean_name is not None:
            setattr(inst, "clean_name", clean_name)
        if institution_clean_name is not None:
            setattr(inst, "institution_clean_name", institution_clean_name)
        if country is not None:
            setattr(inst, "country", country)
        if province is not None:
            setattr(inst, "province", province)
        if city is not None:
            setattr(inst, "city", city)
        if district is not None:
            setattr(inst, "district", district)
        if address is not None:
            setattr(inst, "address", address)
        self._finalize(commit=True)
        return True
