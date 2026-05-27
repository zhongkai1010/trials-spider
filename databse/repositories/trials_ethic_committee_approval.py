"""trials_ethic_committee_approval -- Repository

伦理委员会审批汇总表按 (name, third_party_id, source) upsert
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from databse.models import TrialEthicCommitteeApproval
from databse.repositories.base import BaseRepository


class TrialsEthicCommitteeApprovalRepository(BaseRepository[TrialEthicCommitteeApproval]):
    model = TrialEthicCommitteeApproval

    def count_candidates(self, *, category: str, is_manual: int = 0) -> int:
        return (
            self.session.query(self.model)
            .filter(self.model.category == category, self.model.is_manual == is_manual)
            .count()
        )

    def count_all_non_manual(self) -> int:
        return self.session.query(self.model).filter(self.model.is_manual == 0).count()

    def fetch_candidates_range(
        self,
        offset: int,
        limit: int,
        *,
        category: str,
        is_manual: int = 0,
    ) -> List[Dict[str, Any]]:
        rows = (
            self.session.query(self.model)
            .filter(self.model.category == category, self.model.is_manual == is_manual)
            .order_by(self.model.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
                "category": str(getattr(r, "category") or ""),
                "source": str(getattr(r, "source") or ""),
                "third_party_id": str(getattr(r, "third_party_id") or ""),
                "is_manual": int(getattr(r, "is_manual") or 0),
            }
            for r in rows
        ]

    def fetch_all_candidates(self) -> List[Dict[str, Any]]:
        rows = (
            self.session.query(self.model)
            .filter(
                self.model.is_manual == 0,
                self.model.clean_name.isnot(None),
                self.model.clean_name != "",
            )
            .order_by(self.model.clean_name, self.model.id)
            .all()
        )
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or "").strip(),
                "contact_name": str(getattr(r, "contact_name") or "").strip(),
                "contact_phone": str(getattr(r, "contact_phone") or "").strip(),
                "contact_email": str(getattr(r, "contact_email") or "").strip(),
                "contact_address": str(getattr(r, "contact_address") or "").strip(),
            }
            for r in rows
        ]

    def fetch_all_non_manual_range(
        self,
        offset: int,
        limit: int,
    ) -> List[Dict[str, Any]]:
        rows = (
            self.session.query(self.model)
            .filter(self.model.is_manual == 0)
            .order_by(self.model.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
            }
            for r in rows
        ]

    def update_name_clean_name(self, record_id: int, clean_name: str) -> None:
        inst = self.session.get(self.model, record_id)
        if inst:
            setattr(inst, "clean_name", clean_name)
            self.session.commit()

    def update_clean_name_and_set_manual(self, record_id: int, clean_name: str) -> None:
        inst = self.session.get(self.model, record_id)
        if inst:
            setattr(inst, "clean_name", clean_name)
            setattr(inst, "is_manual", 1)
            self.session.commit()

    def update_clean_name_and_category(self, record_id: int, clean_name: str, category: str) -> None:
        inst = self.session.get(self.model, record_id)
        if inst:
            setattr(inst, "clean_name", clean_name)
            setattr(inst, "category", category)
            self.session.commit()

    def upsert(
        self,
        name: str,
        third_party_id: str,
        source: str,
        clean_name: Optional[str] = None,
        approval_date: Optional[str] = None,
        review_conclusion: Optional[str] = None,
        approval_number: Optional[str] = None,
        contact_name: Optional[str] = None,
        contact_phone: Optional[str] = None,
        contact_email: Optional[str] = None,
        contact_address: Optional[str] = None,
        category: Optional[str] = None,
        is_manual: int = 0,
        is_sync: int = 0,
    ) -> bool:
        n = (name or "").strip()
        tpid = (third_party_id or "").strip()
        src = (source or "").strip()
        if not n or not src:
            return False

        existing = self.get_or_none(name=n, third_party_id=tpid, source=src)

        if existing:
            if int(getattr(existing, "is_manual") or 0):
                return True
            if clean_name is not None:
                setattr(existing, "clean_name", clean_name)
            if approval_date is not None:
                setattr(existing, "approval_date", approval_date)
            if review_conclusion is not None:
                setattr(existing, "review_conclusion", review_conclusion)
            if approval_number is not None:
                setattr(existing, "approval_number", approval_number)
            if contact_name is not None:
                setattr(existing, "contact_name", contact_name)
            if contact_phone is not None:
                setattr(existing, "contact_phone", contact_phone)
            if contact_email is not None:
                setattr(existing, "contact_email", contact_email)
            if contact_address is not None:
                setattr(existing, "contact_address", contact_address)
            if category is not None:
                setattr(existing, "category", category)
            setattr(existing, "is_manual", is_manual)
            setattr(existing, "is_sync", 1 if int(is_sync) == 1 else 0)
            self.session.commit()
        else:
            self.session.add(
                self.model(
                    name=n,
                    clean_name=clean_name,
                    third_party_id=tpid,
                    approval_date=approval_date,
                    review_conclusion=review_conclusion,
                    approval_number=approval_number,
                    contact_name=contact_name,
                    contact_phone=contact_phone,
                    contact_email=contact_email,
                    contact_address=contact_address,
                    category=category,
                    source=src,
                    is_manual=is_manual,
                    is_sync=1 if int(is_sync) == 1 else 0,
                )
            )
            self.session.commit()
        return True
