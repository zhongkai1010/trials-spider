"""cde_consultation -- Repository

附条件批准品种公示按 (variety_name, indication) 唯一 upsert

迁移自 ``apps/cde/database/cde_conditional.py``

"""

from typing import Any, Dict, List, Optional, Tuple

from databse.models import CDEConsultation
from databse.repositories.base import BaseRepository


class CDEConsultationRepository(BaseRepository[CDEConsultation]):
    model = CDEConsultation

    def exists_by_variety_indication(self, variety: str, indication: str) -> bool:

        return self.exists(variety_name=variety, indication=indication)

    @staticmethod
    def _record_to_data(record: Dict[str, Any], *, is_sync: int = 0) -> Dict[str, Any]:
        """将平铺后的单行转为 model kwargs."""

        def _cell(value: Any) -> str:
            if value is None:
                return ""
            return str(value).strip()

        return {
            "variety_name": _cell(record.get("ypmc")),
            "marketing_authorization_holder": _cell(record.get("ssxkcyr")),
            "indication": _cell(record.get("instruction")),
            "conditional_approval_date": _cell(record.get("bcftjpzDate")),
            "conditional_study_years": _cell(record.get("ftjpzLimit")),
            "certificate_validity": _cell(record.get("ypzczsyxq")),
            "variety_status": _cell(record.get("state")),
            "is_sync": 1 if int(is_sync) == 1 else 0,
        }

    def upsert_batch(
        self,
        records: List[Dict[str, Any]],
        *,
        is_sync: int = 0,
    ) -> Tuple[int, int]:
        """按 ``(variety_name, indication)`` 批量插入或更新附条件批准品种列表.

        Args:
            records: 接口 ``data.records`` 经平铺后的行列表.
            is_sync: 写入 ``is_sync``, 默认 0.

        Returns:
            ``(written, skipped)``.
        """
        data_list: List[Optional[Dict[str, Any]]] = [self._record_to_data(r, is_sync=is_sync) for r in records]

        return self.batch_upsert(data_list, unique_keys=["variety_name", "indication"])
