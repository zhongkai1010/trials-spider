"""cde_accept -- Repository

受理品种按 acceptid_code 唯一 upsert。

迁移自 ``apps/cde/database/cde_accept.py``。
"""

from typing import Any, Dict, List, Optional, Tuple

from databse.models import CDEAccept
from databse.repositories.base import BaseRepository


class CDEAcceptRepository(BaseRepository[CDEAccept]):
    model = CDEAccept

    def get_by_acceptid_code(self, code: str) -> Optional[CDEAccept]:
        return self.get_or_none(acceptid_code=code)

    def get_by_accept_id(self, accept_id: str) -> Optional[CDEAccept]:
        return self.get_or_none(accept_id=accept_id)

    # ── 批量 upsert ──

    @staticmethod
    def _record_to_data(record: Dict[str, Any], *, is_sync: int = 0) -> Optional[Dict[str, Any]]:
        """将 API record 转为 model kwargs；无效记录返回 None。"""
        acceptid_code = str(record.get("acceptidCODE") or "").strip()
        accept_id = str(record.get("acceptid") or "").strip()
        if not accept_id or not acceptid_code:
            return None
        return {
            "acceptid_code": acceptid_code,
            "accept_id": accept_id,
            "drug_name": str(record.get("drgnamecn") or "").strip(),
            "drug_type": str(record.get("drugtype") or "").strip(),
            "application_type": str(record.get("applytype") or "").strip(),
            "registration_class": str(record.get("registerkind") or "").strip(),
            "company_name": str(record.get("companys") or "").strip(),
            "acceptance_date": str(record.get("createdate") or "").strip(),
            "is_sync": 1 if int(is_sync) == 1 else 0,
        }

    def upsert_batch(
        self,
        records: List[Dict[str, Any]],
        *,
        is_sync: int = 0,
    ) -> Tuple[int, int]:
        """按 ``acceptid_code`` 批量插入或更新受理品种记录。

        Args:
            records: API 返回的 record 列表（含 acceptid、acceptidCODE 等）。
            is_sync: 写入 ``is_sync`` 列，默认 0。

        Returns:
            ``(written, skipped)``。
        """
        data_list = [self._record_to_data(r, is_sync=is_sync) for r in records]
        return self.batch_upsert(data_list, unique_keys=["acceptid_code"])
