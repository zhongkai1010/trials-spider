"""cde_review_direct -- Repository

直接行政审批任务公示按 accept_id 唯一 upsert

迁移自 ``apps/cde/database/cde_review_direct.py``

"""
from typing import Any, Dict, List, Optional, Tuple

from databse.models import CDEReviewDirect
from databse.repositories.base import BaseRepository


class CDEReviewDirectRepository(BaseRepository[CDEReviewDirect]):
    model = CDEReviewDirect

    def get_by_accept_id(self, accept_id: str) -> Optional[CDEReviewDirect]:

        return self.get_or_none(accept_id=accept_id)

    @staticmethod
    def _record_to_data(
            record: Dict[str, Any],
        *,
        publicity_type: str,
            is_sync: int = 0,
    ) -> Optional[Dict[str, Any]]:
        """将 API record 转为 model kwargs;受理号为空返回 None."""
        accept_id = str(record.get("acceptid") or "").strip()
        if not accept_id:
            return None
        return {
            "accept_id": accept_id,
            "drug_name": str(record.get("drgnamecn") or "").strip(),
            "drug_type": str(record.get("drugtype") or "").strip(),
            "acceptance_date": str(record.get("createdate") or "").strip(),
            "publicity_type": publicity_type,
            "is_sync": 1 if int(is_sync) == 1 else 0,
        }

    def upsert_batch(
        self,
        records: List[Dict[str, Any]],
        *,
        publicity_type: str,
        is_sync: int = 0,
    ) -> Tuple[int, int]:
        """按 ``accept_id`` 批量插入或更新直接行政审批公示记录.

        Args:
            records: ``getApprovalList`` 返回的 ``records`` 列表.
            publicity_type: 当前公示类型展示文案.
            is_sync: 写入 ``is_sync`` 列, 默认 0.

        Returns:
            ``(written, skipped)``.
        """
        data_list = [self._record_to_data(r, publicity_type=publicity_type, is_sync=is_sync) for r in records]

        return self.batch_upsert(data_list, unique_keys=["accept_id"])