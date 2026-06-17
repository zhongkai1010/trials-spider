"""cde_default -- Repository

临床试验默示许可按 nid_code 唯一 upsert

迁移自 ``apps/cde/database/cde_default.py``

"""

from typing import Any, Optional

from sqlalchemy import select

from database.models import CDEAccept, CDEDefault
from database.repositories.base import BaseRepository


class CDEDefaultRepository(BaseRepository[CDEDefault]):
    model = CDEDefault

    def get_by_nid_code(self, code: str) -> Optional[CDEDefault]:
        """按 nid_code 查询单条默认审批记录。"""
        return self.get_or_none(nid_code=code)

    def get_by_accept_id(self, accept_id: str) -> Optional[CDEDefault]:
        """按受理号查询单条记录。"""
        return self.get_or_none(accept_id=accept_id)

    @staticmethod
    def _record_to_data(record: dict[str, Any], *, drug_type: str = "", acceptid_code: str = "") -> Optional[dict[str, Any]]:
        """将 API record 转为 model kwargs;受理号或 nidCODE 为空返回 None."""
        accept_id = str(record.get("acceptid") or "").strip()
        nid_code = str(record.get("nidCODE") or "").strip()
        if not accept_id or not nid_code:
            return None
        return {
            "accept_id": accept_id,
            "acceptid_code": acceptid_code,
            "drug_name": str(record.get("drgnamecn") or "").strip(),
            "drug_type": drug_type,
            "applicant_name": str(record.get("companys") or "").strip(),
            "indication": str(record.get("lcmsxkIndication") or "").strip(),
            "registration_class": str(record.get("lcmsxkRegisterkind") or "").strip(),
            "nid_code": nid_code,
        }

    def _fetch_accept_map(self, accept_ids: list[str]) -> dict[str, dict[str, str]]:
        """根据 accept_id 列表查询 cde_accept，返回 {accept_id: {drug_type, acceptid_code}}."""
        if not accept_ids:
            return {}
        rows = (
            self.session.execute(
                select(
                    CDEAccept.accept_id,
                    CDEAccept.drug_type,
                    CDEAccept.acceptid_code,
                ).where(CDEAccept.accept_id.in_(accept_ids))
            )
            .mappings()
            .all()
        )
        result: dict[str, dict[str, str]] = {}
        for row in rows:
            aid = (row["accept_id"] or "").strip()
            if aid and aid not in result:
                result[aid] = {
                    "drug_type": (row["drug_type"] or "").strip(),
                    "acceptid_code": (row["acceptid_code"] or "").strip(),
                }
        return result

    def upsert_batch(
        self,
        records: list[dict[str, Any]],
    ) -> tuple[int, int]:
        """按 ``nid_code`` 批量插入或更新默示许可列表记录.

        Args:
            records: ``getCliniCalList`` 返回的 ``records`` 列表.

        Returns:
            ``(written, skipped)``.
        """
        raw_accept_ids = [str(r.get("acceptid") or "").strip() for r in records]
        valid_ids = [aid for aid in raw_accept_ids if aid]
        accept_map = self._fetch_accept_map(valid_ids)

        data_list = [
            self._record_to_data(
                r,
                drug_type=accept_map.get(aid, {}).get("drug_type", ""),
                acceptid_code=accept_map.get(aid, {}).get("acceptid_code", ""),
            )
            for r, aid in zip(records, raw_accept_ids)
        ]

        return self.batch_upsert(data_list, unique_keys=["nid_code"])
