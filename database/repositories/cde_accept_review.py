"""cde_accept_review -- Repository

审评进度在审品种按 acceptid_code 唯一 upsert

迁移自 ``apps/cde/database/cde_accept_review.py``

"""

from typing import Any, Optional

from database.models import CDEAcceptReview
from database.repositories.base import BaseRepository


class CDEAcceptReviewRepository(BaseRepository[CDEAcceptReview]):
    model = CDEAcceptReview

    def get_by_acceptid_code(self, code: str) -> Optional[CDEAcceptReview]:
        """按 acceptid_code 查询单条受理审查记录。"""
        return self.get_or_none(acceptid_code=code)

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

    def upsert(  # pyrefly: ignore
        self,
        record: dict[str, Any],
    ) -> tuple[int, int]:
        """按 ``acceptid_code`` 插入或更新一条在审品种记录.

        Args:
            record: API 返回的 record 字典.

        Returns:
            ``(written, skipped)``.
        """
        data = self._record_to_data(record)
        if data is None:
            return 0, 0
        written, _ = self.batch_upsert([data], unique_keys=["acceptid_code"])

        return (written, 0)

    def upsert_many(
        self,
        records: list[dict[str, Any]],
        *,
        commit: bool = True,
    ) -> tuple[int, int]:
        """批量 upsert 在审品种记录。

        Args:
            records: API 返回的 record 字典列表。
            commit: 是否自动提交，默认 True。

        Returns:
            ``(written, skipped)``。
        """
        rows = [self._record_to_data(record) for record in records]
        return self.batch_upsert(rows, unique_keys=["acceptid_code"], commit=commit)
