"""cde_default -- Repository

临床试验默示许可按 nid_code 唯一 upsert。

迁移自 ``apps/cde/database/cde_default.py``。
"""

from typing import Any, Dict, List, Optional, Tuple

from databse.models import CDEDefault
from databse.repositories.base import BaseRepository


class CDEDefaultRepository(BaseRepository[CDEDefault]):
    model = CDEDefault

    def get_by_nid_code(self, code: str) -> Optional[CDEDefault]:
        return self.get_or_none(nid_code=code)

    def get_by_accept_id(self, accept_id: str) -> Optional[CDEDefault]:
        return self.get_or_none(accept_id=accept_id)

    # ── 批量 upsert ──

    @staticmethod
    def _record_to_data(record: Dict[str, Any], *, is_sync: int = 0) -> Optional[Dict[str, Any]]:
        """将 API record 转为 model kwargs；受理号或 nidCODE 为空返回 None。"""
        accept_id = str(record.get("acceptid") or "").strip()
        nid_code = str(record.get("nidCODE") or "").strip()
        if not accept_id or not nid_code:
            return None
        return {
            "accept_id": accept_id,
            "drug_name": str(record.get("drgnamecn") or "").strip(),
            "applicant_name": str(record.get("companys") or "").strip(),
            "indication": str(record.get("lcmsxkIndication") or "").strip(),
            "registration_class": str(record.get("lcmsxkRegisterkind") or "").strip(),
            "nid_code": nid_code,
            "is_sync": 1 if int(is_sync) == 1 else 0,
        }

    def upsert_batch(
        self,
        records: List[Dict[str, Any]],
        *,
        is_sync: int = 0,
    ) -> Tuple[int, int]:
        """按 ``nid_code`` 批量插入或更新默示许可列表记录。

        Args:
            records: ``getCliniCalList`` 返回的 ``records`` 列表。
            is_sync: 写入 ``is_sync`` 列，默认 0。

        Returns:
            ``(written, skipped)``。
        """
        data_list = [self._record_to_data(r, is_sync=is_sync) for r in records]
        return self.batch_upsert(data_list, unique_keys=["nid_code"])
