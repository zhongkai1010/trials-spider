"""trials_standard_ethic_committee -- Repository

标准伦理委员会表按 (name, clean_name) upsert
"""

from __future__ import annotations

import json
from typing import Optional

from common.json_utils import merge_aliases_cn_json
from databse.models import TrialStandardEthicCommittee
from databse.repositories.base import BaseRepository


class TrialStandardEthicCommitteeRepository(BaseRepository[TrialStandardEthicCommittee]):
    model = TrialStandardEthicCommittee

    def upsert(
        self,
        name: str,
        clean_name: str,
        aliases: Optional[str] = None,
        contact_name: Optional[str] = None,
        contact_phone: Optional[str] = None,
        contact_email: Optional[str] = None,
        contact_address: Optional[str] = None,
        is_manual: int = 0,
        is_sync: int = 0,
    ) -> bool:
        n = (name or "").strip()
        cn = (clean_name or "").strip()
        if not n:
            return False

        existing = self.get_or_none(name=n, clean_name=cn)

        if existing:
            if int(getattr(existing, "is_manual") or 0):
                return True
            if aliases is not None:
                existing_aliases = getattr(existing, "aliases") or ""
                new_list = self._parse_aliases_list(aliases)
                merged = existing_aliases
                for alias in new_list:
                    merged = merge_aliases_cn_json(merged, alias)
                setattr(existing, "aliases", merged)
            if contact_name is not None:
                setattr(existing, "contact_name", contact_name)
            if contact_phone is not None:
                setattr(existing, "contact_phone", contact_phone)
            if contact_email is not None:
                setattr(existing, "contact_email", contact_email)
            if contact_address is not None:
                setattr(existing, "contact_address", contact_address)
            setattr(existing, "is_manual", is_manual)
            setattr(existing, "is_sync", 1 if int(is_sync) == 1 else 0)
            self.session.commit()
        else:
            self.session.add(
                self.model(
                    name=n,
                    clean_name=cn,
                    aliases=aliases,
                    contact_name=contact_name,
                    contact_phone=contact_phone,
                    contact_email=contact_email,
                    contact_address=contact_address,
                    is_manual=is_manual,
                    is_sync=1 if int(is_sync) == 1 else 0,
                )
            )
            self.session.commit()
        return True

    @staticmethod
    def _parse_aliases_list(raw: str) -> list[str]:
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return [str(x).strip() for x in data if str(x).strip()]
        except Exception:
            pass
        s = raw.strip()
        return [s] if s else []
