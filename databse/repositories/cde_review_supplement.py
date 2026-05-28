"""cde_review_supplement -- Repository

补充资料任务公示按 accept_id 唯一 upsert

迁移自 ``apps/cde/database/cde_review_supplement.py``

"""

from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select

from databse.models import CDEReviewSupplement, CDETimelineAccept
from databse.repositories.base import BaseRepository


class CDEReviewSupplementRepository(BaseRepository[CDEReviewSupplement]):
    model = CDEReviewSupplement

    def get_by_accept_id(self, accept_id: str) -> Optional[CDEReviewSupplement]:

        return self.get_or_none(accept_id=accept_id)

    @staticmethod
    def _lamp_str(value: Any) -> str:
        """将接口进度码转为字符串."""
        if value is None:
            return ""
        return str(value)

    @staticmethod
    def _record_to_data(
        record: Dict[str, Any],
        *,
        publicity_type: str,
        review_department: str,
        review_branch: str,
        type_label: str,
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
            "acceptance_date": str(record.get("createdate") or "").strip(),
            "drug_name": str(record.get("drgnamecn") or "").strip(),
            "drug_type": drug_type,
            "task_start_time": str(record.get("taskstrtdate") or "").strip(),
            "review_status": str(record.get("spzt") or "").strip(),
            "pharmacology_toxicology": CDEReviewSupplementRepository._lamp_str(record.get("yldl")),
            "clinical": CDEReviewSupplementRepository._lamp_str(record.get("lc")),
            "pharmacy": CDEReviewSupplementRepository._lamp_str(record.get("yx")),
            "statistics": CDEReviewSupplementRepository._lamp_str(record.get("tj")),
            "clinical_pharmacology": CDEReviewSupplementRepository._lamp_str(record.get("lcyl")),
            "compliance": CDEReviewSupplementRepository._lamp_str(record.get("hg")),
            "remark": str(record.get("planChkMemo") or "").strip(),
            "publicity_type": publicity_type,
            "review_department": review_department,
            "review_branch": review_branch,
            "type": type_label,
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
        review_department: str,
        review_branch: str,
        type_label: str,
        is_sync: int = 0,
    ) -> Tuple[int, int]:
        """按 ``accept_id`` 批量插入或更新补充资料公示记录.

        Args:
            records: ``getNewTaskList`` fb返回的 ``records`` 列表
            publicity_type: 当前公示类型展示文案
            review_department: 当前审评部门展示文案
            review_branch: 综合或专业化药/中药生物制品及其它为空字符串
            type_label: 写入 ``type`` 列的页面维度标签
            is_sync: 写入 ``is_sync`` 列默认 0

        Returns:
            ``(written, skipped)``
        """
        raw_accept_ids = [str(r.get("acceptid") or "").strip() for r in records]
        valid_ids = [aid for aid in raw_accept_ids if aid]
        timeline_map = self._fetch_timeline_map(valid_ids)

        data_list = [
            self._record_to_data(
                r,
                publicity_type=publicity_type,
                review_department=review_department,
                review_branch=review_branch,
                type_label=type_label,
                is_sync=is_sync,
                acceptid_code=timeline_map.get(aid, {}).get("acceptid_code", ""),
                company_name=timeline_map.get(aid, {}).get("company_name", ""),
                drug_type=timeline_map.get(aid, {}).get("drug_type", ""),
            )
            for r, aid in zip(records, raw_accept_ids)
        ]

        return self.batch_upsert(data_list, unique_keys=["accept_id"])
