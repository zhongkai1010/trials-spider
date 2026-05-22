"""cde_trials_investigators -- Repository

研究者明细按 (registration_number, institution_name, name) 唯一 upsert

迁移自 ``apps/cde_trial/database/cde_trials_investigators.py``

"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy import func

from databse.models import CDETrialInvestigator
from databse.repositories.base import BaseRepository


class CDETrialsInvestigatorsRepository(BaseRepository[CDETrialInvestigator]):
    model = CDETrialInvestigator

    def list_by_registration_number(self, reg: str) -> List[CDETrialInvestigator]:

        return self.list_by(registration_number=reg, limit=-1)

    def count_principal_by_registration_number(self, reg: str) -> int:
        """统计指定登记号的主要研究者人数."""
        rn = (reg or "").strip()
        if not rn:
            return 0
        return self.count(registration_number=rn, is_principal_investigator=1)

    def upsert(
        self,
        registration_number: str,
        institution_name: str,
        name: str,
        degree: Optional[str] = None,
        professional_title: Optional[str] = None,
        phone: Optional[str] = None,
        email: Optional[str] = None,
        postal_address: Optional[str] = None,
        postal_code: Optional[str] = None,
        country_or_region: Optional[str] = None,
        province: Optional[str] = None,
        city: Optional[str] = None,
        is_principal_investigator: int = 0,
        *,
        commit: bool = True,
    ) -> None:
        """按 ``(registration_number, institution_name, name)`` upsert.

        更新时有值优先is_principal_investigator 曾为 1 则保持 1
            registration_number: 登记号
            institution_name: 所属机构名称
            name: 研究者姓名
            degree: 学位
            professional_title: 职称
            phone: 电话
            email: 邮箱
            postal_address: 通讯地址
            postal_code: 邮编
            country_or_region: 国家或地区
            province: 省州
            city: 市
            is_principal_investigator: 是否主要研究者0/1默认 0
            commit: 是否自动提交默认 ``True``
        """
        rn = (registration_number or "").strip()
        inst = (institution_name or "").strip()
        nm = (name or "").strip()
        if not rn or not inst or not nm:
            return

        existing = self.get_or_none(registration_number=rn, institution_name=inst, name=nm)

        if existing:
            if degree:
                setattr(existing, "degree", degree)

            if professional_title:
                setattr(existing, "professional_title", professional_title)

            if phone:
                setattr(existing, "phone", phone)

            if email:
                setattr(existing, "email", email)

            if postal_address:
                setattr(existing, "postal_address", postal_address)

            if postal_code:
                setattr(existing, "postal_code", postal_code)

            if country_or_region:
                setattr(existing, "country_or_region", country_or_region)

            if province:
                setattr(existing, "province", province)

            if city:
                setattr(existing, "city", city)
            new_pi = (
                1
                if (int(getattr(existing, "is_principal_investigator") or 0) == 1 or is_principal_investigator == 1)
                else 0
            )
            setattr(existing, "is_principal_investigator", new_pi)
            if commit:
                self.session.commit()
        else:
            data = dict(
                registration_number=rn,
                institution_name=inst,
                name=nm,
                degree=degree or None,
                professional_title=professional_title or None,
                phone=phone or None,
                email=email or None,
                postal_address=postal_address or None,
                postal_code=postal_code or None,
                country_or_region=country_or_region or None,
                province=province or None,
                city=city or None,
                is_principal_investigator=1 if is_principal_investigator == 1 else 0,
            )
            self.session.add(self.model(**data))
            if commit:
                self.session.commit()
            else:
                self.session.flush()

    def _processable_filter(self):
        """可写入研究者汇总表的有效记录过滤条件."""
        m = self.model
        return (
            func.trim(func.coalesce(m.registration_number, "")) != "",
            func.trim(func.coalesce(m.institution_name, "")) != "",
            func.trim(func.coalesce(m.name, "")) != "",
        )

    def count_processable(self) -> int:
        """统计可处理的 CDE 研究者记录数."""
        return self.session.query(self.model).filter(*self._processable_filter()).count()

    def fetch_processable_range(self, offset: int, limit: int) -> List[Dict[str, Any]]:
        """分页读取可处理的 CDE 研究者记录."""
        rows = (
            self.session.query(self.model)
            .filter(*self._processable_filter())
            .order_by(self.model.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            {
                "id": r.id,
                "registration_number": r.registration_number,
                "institution_name": r.institution_name,
                "name": r.name,
                "degree": r.degree,
                "professional_title": r.professional_title,
                "phone": r.phone,
                "email": r.email,
                "country_or_region": r.country_or_region,
                "province": r.province,
                "city": r.city,
                "postal_address": r.postal_address,
            }
            for r in rows
        ]
