"""cde_trial_sponsor -- Repository

申办方明细按 (registration_number, institution_name) 唯一 upsert

迁移自 ``apps/cde_trial/database/cde_trial_sponsor.py``

"""

from __future__ import annotations

from database.models import CDETrialSponsor
from database.repositories.base import BaseRepository


class CDETrialSponsorRepository(BaseRepository[CDETrialSponsor]):
    model = CDETrialSponsor

    def list_by_registration_number(self, reg: str) -> list[CDETrialSponsor]:
        """按登记号查询申办方列表。"""
        return self.list_by(registration_number=reg, limit=-1)

    def upsert(  # pyrefly: ignore
        self,
        registration_number: str,
        institution_name: str,
        contact_name: str | None = None,
        contact_landline: str | None = None,
        contact_mobile: str | None = None,
        contact_email: str | None = None,
        contact_postal_address: str | None = None,
        contact_postal_code: str | None = None,
        *,
        commit: bool = True,
    ) -> None:
        """按 ``(registration_number, institution_name)`` upsert 申办方明细.

        Args:
            registration_number: 登记号
            institution_name: 申办方/机构名称
            commit: 是否自动提交
        """
        rn = (registration_number or "").strip()
        inst = (institution_name or "").strip()
        if not rn or not inst:
            return

        existing = self.get_or_none(registration_number=rn, institution_name=inst)

        if existing:
            if contact_name:
                setattr(existing, "contact_name", contact_name)

            if contact_landline:
                setattr(existing, "contact_landline", contact_landline)

            if contact_mobile:
                setattr(existing, "contact_mobile", contact_mobile)

            if contact_email:
                setattr(existing, "contact_email", contact_email)

            if contact_postal_address:
                setattr(existing, "contact_postal_address", contact_postal_address)

            if contact_postal_code:
                setattr(existing, "contact_postal_code", contact_postal_code)

            if commit:
                self._finalize(commit=True)
        else:
            data = dict(
                registration_number=rn,
                institution_name=inst,
                contact_name=contact_name or None,
                contact_landline=contact_landline or None,
                contact_mobile=contact_mobile or None,
                contact_email=contact_email or None,
                contact_postal_address=contact_postal_address or None,
                contact_postal_code=contact_postal_code or None,
            )

            self.session.add(self.model(**data))

            if commit:
                self._finalize(commit=True)
