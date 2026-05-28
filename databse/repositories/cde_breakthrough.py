"""cde_breakthrough -- Repository

突破性治疗公示按 bcnid_code 唯一 upsert

迁移自 ``apps/cde/database/cde_breakthrough.py``

"""

from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select

from databse.models import CDEAccept, CDEBreakthrough
from databse.repositories.base import BaseRepository


class CDEBreakthroughRepository(BaseRepository[CDEBreakthrough]):
    model = CDEBreakthrough

    def get_by_bcnid_code(self, code: str) -> Optional[CDEBreakthrough]:

        return self.get_or_none(bcnid_code=code)

    @staticmethod
    def _record_to_data(record: Dict[str, Any], *, is_sync: int = 0, drug_type: str = "") -> Optional[Dict[str, Any]]:
        """将合并后的单条 dict 转为 model kwargs;bcnidCODE 为空返回 None."""
        bcnid_code = str(record.get("bcnidCODE") or "").strip()
        if not bcnid_code:
            return None
        return {
            "accept_id": str(record.get("acceptid") or "").strip(),
            "drug_name": str(record.get("drgnamecn") or "").strip(),
            "drug_type": drug_type,
            "registrant": str(record.get("company") or "").strip(),
            "application_date": str(record.get("applyDate") or "").strip(),
            "publicity_date": str(record.get("noticeDate") or "").strip(),
            "publicity_deadline": str(record.get("endNoticeDate") or "").strip(),
            "is_rare_disease": str(record.get("rareDiseaseDrug") or "").strip(),
            "indication": str(record.get("instruction") or "").strip(),
            "reason": str(record.get("noticeReason") or "").strip(),
            "acceptid_code": str(record.get("acceptidCODE") or "").strip(),
            "bcaid_code": str(record.get("bcaidCODE") or "").strip(),
            "bcnid_code": bcnid_code,
            "is_sync": 1 if int(is_sync) == 1 else 0,
        }

    def _fetch_accept_drug_type_map(self, acceptid_codes: List[str]) -> Dict[str, str]:
        """根据 acceptid_code 列表查询 cde_accept，返回 {acceptid_code: drug_type}."""
        if not acceptid_codes:
            return {}
        rows = (
            self.session.execute(
                select(
                    CDEAccept.acceptid_code,
                    CDEAccept.drug_type,
                ).where(CDEAccept.acceptid_code.in_(acceptid_codes))
            )
            .mappings()
            .all()
        )
        result: Dict[str, str] = {}
        for row in rows:
            code = (row["acceptid_code"] or "").strip()
            if code and code not in result:
                result[code] = (row["drug_type"] or "").strip()
        return result

    def upsert_batch(
        self,
        records: List[Dict[str, Any]],
        *,
        is_sync: int = 0,
    ) -> Tuple[int, int]:
        """按 ``bcnid_code`` 批量插入或更新突破性治疗记录.

        Args:
            records: 每条为列表项与详情合并后的 dict.
            is_sync: 写入 ``is_sync`` 列,默认 0.

        Returns:
            ``(written, skipped)``.
        """
        raw_codes = [str(r.get("acceptidCODE") or "").strip() for r in records]
        valid_codes = [c for c in raw_codes if c]
        accept_map = self._fetch_accept_drug_type_map(valid_codes)

        data_list = [
            self._record_to_data(
                r,
                is_sync=is_sync,
                drug_type=accept_map.get(c, ""),
            )
            for r, c in zip(records, raw_codes)
        ]

        return self.batch_upsert(data_list, unique_keys=["bcnid_code"])
