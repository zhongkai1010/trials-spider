"""cde_review_new -- Repository

新报品种公示按 accept_id 唯一 upsert

迁移自 ``apps/cde/database/cde_review_new.py``

"""

from typing import Any, Dict, List, Optional, Tuple

from databse.models import CDEReviewNew
from databse.repositories.base import BaseRepository


class CDEReviewNewRepository(BaseRepository[CDEReviewNew]):
    model = CDEReviewNew

    def get_by_accept_id(self, accept_id: str) -> Optional[CDEReviewNew]:

        return self.get_or_none(accept_id=accept_id)

    def list_by_publicity_type(self, typ: str) -> List[CDEReviewNew]:

        return self.list_by(publicity_type=typ, limit=-1)

    @staticmethod
    def _first_str(record: Dict[str, Any], keys: Tuple[str, ...]) -> str:
        """按候选键顺序取第一个非空字符串."""
        for key in keys:
            raw = record.get(key)
            if raw is None:
                continue
            s = str(raw).strip()
            if s:
                return s
        return ""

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
        review_task_class: str,
        category_from_page: str,
        is_sync: int = 0,
    ) -> Optional[Dict[str, Any]]:
        """将 API record 转为 model kwargs;受理号为空返回 None."""
        accept_id = CDEReviewNewRepository._first_str(
            record,
            ("acceptid", "acceptId", "ACCEPTID", "acceptance_number", "acceptanceNumber", "受理号", "slh"),
        )
        if not accept_id:
            return None
        drug_name = CDEReviewNewRepository._first_str(record, ("drgnamecn", "drugName", "drug_name", "ypmc"))
        center_entry_time = CDEReviewNewRepository._first_str(
            record,
            ("taskstrtdate", "taskStrtDate", "center_entry_time", "承办日期"),
        )
        review_status = CDEReviewNewRepository._first_str(record, ("spzt", "review_status", "审评状态"))
        page_cat = (category_from_page or "").strip()
        category = page_cat or CDEReviewNewRepository._first_str(
            record,
            ("applytype", "applyType", "splx", "jylb", "类别", "lb", "drugType", "drugtype", "drug_category"),
        )
        return {
            "accept_id": accept_id,
            "drug_name": drug_name,
            "center_entry_time": center_entry_time,
            "review_status": review_status,
            "pharmacology_toxicology": CDEReviewNewRepository._lamp_str(record.get("yldl")),
            "clinical": CDEReviewNewRepository._lamp_str(record.get("lc")),
            "pharmacy": CDEReviewNewRepository._lamp_str(record.get("yx")),
            "statistics": CDEReviewNewRepository._lamp_str(record.get("tj")),
            "clinical_pharmacology": CDEReviewNewRepository._lamp_str(record.get("lcyl")),
            "compliance": CDEReviewNewRepository._lamp_str(record.get("hg")),
            "remark": str(record.get("planChkMemo") or "").strip(),
            "publicity_type": publicity_type,
            "review_task_class": review_task_class,
            "category": category,
            "is_sync": 1 if int(is_sync) == 1 else 0,
        }

    def upsert_batch(
        self,
        records: List[Dict[str, Any]],
        *,
        publicity_type: str,
        review_task_class: str,
        category_from_page: str = "",
        is_sync: int = 0,
    ) -> Tuple[int, int]:
        """按 ``accept_id`` 批量插入或更新新报品种公示记录.

        Args:
            records: ``getNewTaskList`` 返回的 ``records`` 列表
            publicity_type: 当前公示类型展示文案

        Returns:
            ``(written, skipped)``
        """
        data_list = [
            self._record_to_data(
                r,
                publicity_type=publicity_type,
                review_task_class=review_task_class,
                category_from_page=category_from_page,
                is_sync=is_sync,
            )
            for r in records
        ]

        return self.batch_upsert(data_list, unique_keys=["accept_id"])
