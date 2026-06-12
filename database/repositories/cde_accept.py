"""cde_accept -- Repository

受理品种按 acceptid_code 唯一 upsert

迁移自 ``apps/cde/database/cde_accept.py``

"""

from typing import Any, Optional

from sqlalchemy import select

from database.models import CDEAccept
from database.repositories.base import BaseRepository

_IN_QUERY_CHUNK = 500


def _chunked(items: list[str], size: int):
    """将 accept_id 列表切成 SQLite 安全的小批次。"""
    for start in range(0, len(items), size):
        yield items[start : start + size]


class CDEAcceptRepository(BaseRepository[CDEAccept]):
    model = CDEAccept

    def get_by_acceptid_code(self, code: str) -> Optional[CDEAccept]:

        return self.get_or_none(acceptid_code=code)

    def get_by_accept_id(self, accept_id: str) -> Optional[CDEAccept]:

        return self.get_or_none(accept_id=accept_id)

    def get_acceptance_date_map(self, accept_ids: list[str]) -> dict[str, str]:
        """按 accept_id 批量查询受理日期映射。"""
        clean_ids = sorted({str(aid or "").strip() for aid in accept_ids if str(aid or "").strip()})
        if not clean_ids:
            return {}

        result: dict[str, str] = {}
        for chunk in _chunked(clean_ids, _IN_QUERY_CHUNK):
            rows = (
                self.session.execute(
                    select(CDEAccept.accept_id, CDEAccept.acceptance_date).where(CDEAccept.accept_id.in_(chunk))
                )
                .mappings()
                .all()
            )
            for row in rows:
                aid = str(row["accept_id"] or "").strip()
                date_val = str(row["acceptance_date"] or "").strip()
                if aid and date_val and aid not in result:
                    result[aid] = date_val
        return result

    @staticmethod
    def _record_to_data(record: dict[str, Any]) -> Optional[dict[str, Any]]:
        """将 API record 转为 model kwargs;无效记录返回 None."""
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
        }

    def upsert_batch(
        self,
        records: list[dict[str, Any]],
    ) -> tuple[int, int]:
        """按 ``acceptid_code`` 批量插入或更新受理品种记录.

        Args:
            records: API 返回的 record 列表(含 acceptid,acceptidCODE 等).

        Returns:
            ``(written, skipped)``.
        """
        data_list = [self._record_to_data(r) for r in records]

        return self.batch_upsert(data_list, unique_keys=["acceptid_code"])
