"""cde_market_drug -- Repository

上市后变更公示按 acceptid_code 唯一 upsert

迁移自 ``apps/cde/database/cde_market_drug.py``

"""

from typing import Any, Dict, List, Optional, Tuple

from databse.models import CDEMarketDrug
from databse.repositories.base import BaseRepository


class CDEMarketDrugRepository(BaseRepository[CDEMarketDrug]):
    model = CDEMarketDrug

    def get_by_acceptid_code(self, code: str) -> Optional[CDEMarketDrug]:

        return self.get_or_none(acceptid_code=code)

    @staticmethod
    def _first_str(record: Dict[str, Any], keys: Tuple[str, ...]) -> str:
        for key in keys:
            raw = record.get(key)
            if raw is None:
                continue
            s = str(raw).strip()
            if s:
                return s
        return ""

    @staticmethod
    def _record_to_data(record: Dict[str, Any], *, is_sync: int = 0) -> Optional[Dict[str, Any]]:
        """将 API record 转为 model kwargs;acceptid_code 为空返回 None."""
        acceptid_code = CDEMarketDrugRepository._first_str(
            record,
            ("acceptidCODE", "acceptid_code", "acceptidCode", "ACCEPTIDCODE", "acceptIdCODE"),
        )
        if not acceptid_code:
            return None

        raw_dl = record.get("is_downloaded") if record.get("is_downloaded") is not None else record.get("isDownloaded")
        is_downloaded = 0
        if raw_dl is not None and str(raw_dl).strip() in ("1", "true", "True", "yes", "Y", "y"):
            is_downloaded = 1

        return {
            "accept_id": CDEMarketDrugRepository._first_str(
                record,
                ("accept_id", "acceptId", "ACCEPT_ID", "acceptid"),
            ),
            "acceptid_code": acceptid_code,
            "createddate": CDEMarketDrugRepository._first_str(
                record,
                ("createddate", "createDate", "createdDate", "createTime"),
            ),
            "companys": CDEMarketDrugRepository._first_str(
                record,
                ("companys", "company", "companysName", "applicant"),
            ),
            "drgnamecn": CDEMarketDrugRepository._first_str(
                record,
                ("drgnamecn", "drugName", "drug_name", "ypmc"),
            ),
            "drug_type": CDEMarketDrugRepository._first_str(
                record,
                ("drugtype", "drugType", "drug_type", "ypzl"),
            ),
            "registerkind": CDEMarketDrugRepository._first_str(
                record,
                ("registerkind", "registerKind", "register_kind", "zcdl"),
            ),
            "attachment": CDEMarketDrugRepository._first_str(
                record,
                ("attachment", "fj", "fileUrl", "file_url", "annex"),
            ),
            "public_notice_date": CDEMarketDrugRepository._first_str(
                record,
                (
                    "public_notice_date",
                    "publicNoticeDate",
                    "noticeDate",
                    "notice_date",
                    "gsrq",
                    "publicdate",
                    "publicDate",
                ),
            ),
            "is_downloaded": is_downloaded,
            "is_sync": 1 if int(is_sync) == 1 else 0,
        }

    def upsert_batch(
        self,
        records: List[Dict[str, Any]],
        *,
        is_sync: int = 0,
    ) -> Tuple[int, int]:
        """按 ``acceptid_code`` 批量插入或更新上市后变更列表记录.

        已下载详情的行不把 ``is_downloaded`` 回写为 0

        Args:
            records: ``getPostMarketList`` 返回的 ``records`` 列表
            is_sync: 写入 ``is_sync`` 列默认 0

        Returns:
            ``(written, skipped)``
        """
        written, skipped = 0, 0

        for record in records:
            data = self._record_to_data(record, is_sync=is_sync)

            if data is None:
                skipped += 1

                continue
            existing = self.get_or_none(acceptid_code=data["acceptid_code"])

            if existing:
                orig_downloaded = int(getattr(existing, "is_downloaded") or 0)

                for k, v in data.items():
                    setattr(existing, k, v)

                if orig_downloaded == 1:
                    setattr(existing, "is_downloaded", 1)
            else:
                self.session.add(self.model(**data))
            written += 1

        self.session.commit()

        return written, skipped

    def list_pending_details(self) -> List[str]:
        """TBD."""
        rows = (
            self.session.query(self.model)
            .filter(
                self.model.is_downloaded == 0,
                self.model.acceptid_code.isnot(None),
                self.model.acceptid_code != "",
            )
            .order_by(self.model.id)
            .all()
        )
        result: List[str] = []
        for r in rows:
            code = str(getattr(r, "acceptid_code") or "")
            if code:
                result.append(code)
        return result

    def update_from_detail(
        self,
        acceptid_code: str,
        payload: Dict[str, Any],
    ) -> None:
        existing = self.get_or_none(acceptid_code=acceptid_code.strip())
        if not existing:
            return
        for field in (
            "accept_id",
            "drgnamecn",
            "createddate",
            "companys",
            "drug_type",
            "registerkind",
            "attachment",
            "public_notice_date",
        ):
            if field in payload:
                setattr(existing, field, str(payload.get(field) or ""))
        setattr(existing, "is_downloaded", 1)
        self.session.commit()
