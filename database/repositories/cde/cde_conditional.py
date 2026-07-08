"""cde_conditional -- Repository

附条件批准品种公示按 (variety_name, indication) 唯一 upsert

迁移自 ``apps/cde/database/cde_conditional.py``

"""

from typing import Any, Optional

from database.models import CDEConditional
from database.repositories.base import BaseRepository


class CDEConditionalRepository(BaseRepository[CDEConditional]):
    model = CDEConditional

    def exists_by_variety_indication(self, variety: str, indication: str) -> bool:
        """按品种和适应症判断记录是否存在。"""
        return self.exists(variety_name=variety, indication=indication)

    @staticmethod
    def _record_to_data(record: dict[str, Any]) -> dict[str, Any]:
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
        }

    def upsert_batch(
        self,
        records: list[dict[str, Any]],
    ) -> tuple[int, int]:
        """按 ``(variety_name, indication)`` 批量插入或更新附条件批准品种列表.

        Args:
            records: 接口 ``data.records`` 经平铺后的行列表.

        Returns:
            ``(written, skipped)``.
        """
        data_list: list[Optional[dict[str, Any]]] = [self._record_to_data(r) for r in records]

        return self.batch_upsert(data_list, unique_keys=["variety_name", "indication"])
