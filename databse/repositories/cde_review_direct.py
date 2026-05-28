"""cde_review_direct -- Repository

直接行政审批任务公示按 accept_id 唯一 upsert

迁移自 ``apps/cde/database/cde_review_direct.py``

"""

from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select

from databse.models import CDEReviewDirect, CDETimelineAccept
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
        acceptid_code: str = "",
        company_name: str = "",
        drug_type: str = "",
    ) -> Optional[Dict[str, Any]]:
        """将 API record 转为 model kwargs;受理号为空返回 None."""
        accept_id = str(record.get("acceptid") or "").strip()
        if not accept_id:
            return None
        return {
            "accept_id": accept_id,
            "acceptid_code": acceptid_code,
            "company_name": company_name,
            "drug_name": str(record.get("drgnamecn") or "").strip(),
            "drug_type": drug_type or str(record.get("drugtype") or "").strip(),
            "acceptance_date": str(record.get("createdate") or "").strip(),
            "publicity_type": publicity_type,
            "is_sync": 1 if int(is_sync) == 1 else 0,
        }

    def _fetch_timeline_map(self, accept_ids: List[str]) -> Dict[str, Dict[str, str]]:
        """根据 accept_id 列表查询 cde_timeline_accept，返回 {accept_id: {acceptid_code, company_name, drug_type}}."""
        if not accept_ids:
            return {}
        rows = (
            self.session.execute(
                select(
                    CDETimelineAccept.accept_id,
                    CDETimelineAccept.acceptid_code,
                    CDETimelineAccept.company_name,
                    CDETimelineAccept.drug_type,
                ).where(CDETimelineAccept.accept_id.in_(accept_ids))
            )
            .mappings()
            .all()
        )
        result: Dict[str, Dict[str, str]] = {}
        for row in rows:
            aid = (row["accept_id"] or "").strip()
            if aid and aid not in result:
                result[aid] = {
                    "acceptid_code": (row["acceptid_code"] or "").strip(),
                    "company_name": (row["company_name"] or "").strip(),
                    "drug_type": (row["drug_type"] or "").strip(),
                }
        return result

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
        raw_accept_ids = [str(r.get("acceptid") or "").strip() for r in records]
        valid_ids = [aid for aid in raw_accept_ids if aid]
        timeline_map = self._fetch_timeline_map(valid_ids)

        data_list = [
            self._record_to_data(
                r,
                publicity_type=publicity_type,
                is_sync=is_sync,
                acceptid_code=timeline_map.get(aid, {}).get("acceptid_code", ""),
                company_name=timeline_map.get(aid, {}).get("company_name", ""),
                drug_type=timeline_map.get(aid, {}).get("drug_type", ""),
            )
            for r, aid in zip(records, raw_accept_ids)
        ]

        return self.batch_upsert(data_list, unique_keys=["accept_id"])
