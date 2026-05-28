"""cde_priority -- Repository

优先审评公示按 prid_code 唯一 upsert列表与详情合并后入库

迁移自 ``apps/cde/database/cde_priority.py``

"""

from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select

from databse.models import CDEAccept, CDEPriority
from databse.repositories.base import BaseRepository


class CDEPriorityRepository(BaseRepository[CDEPriority]):
    model = CDEPriority

    def get_by_prid_code(self, code: str) -> Optional[CDEPriority]:

        return self.get_or_none(prid_code=code)

    def get_by_accept_id(self, accept_id: str) -> Optional[CDEPriority]:

        return self.get_or_none(accept_id=accept_id)

    @staticmethod
    def merge_list_and_detail(
        list_record: Dict[str, Any],
        detail_response: Dict[str, Any],
    ) -> Dict[str, Any]:
        """合并列表单条与详情接口顶层 JSON, 详情 ``data`` 中非空字段覆盖列表同名字段."""
        merged: Dict[str, Any] = dict(list_record)
        body = detail_response.get("data")
        if not isinstance(body, dict):
            return merged

        for key, raw in body.items():
            if raw is None:
                continue

            if isinstance(raw, str) and not raw.strip():
                continue
            merged[key] = raw

        return merged

    @staticmethod
    def _scalar_str(value: Any) -> str:
        if value is None:
            return ""
        s = str(value).strip()
        return s

    @staticmethod
    def _notice_type_label(raw: Any) -> str:
        """将 ``noticeType`` 整数码转为公示状态文案."""
        try:
            i = int(raw)
        except (TypeError, ValueError):
            return CDEPriorityRepository._scalar_str(raw)
        mapping = {0: "作废", 1: "待纳入", 2: "已纳入", 3: "终止程序"}
        return mapping.get(i, str(i))

    @staticmethod
    def _build_reason(merged: Dict[str, Any]) -> str:
        """由列表 ``endNoticeDate`` 与详情 ``noticeReason`` 拼 ``reason`` 列."""
        parts: list[str] = []
        end_notice = CDEPriorityRepository._scalar_str(merged.get("endNoticeDate"))
        if end_notice:
            parts.append(f"公示截止:{end_notice}")
        notice_reason = CDEPriorityRepository._scalar_str(merged.get("noticeReason"))
        if notice_reason:
            parts.append(notice_reason)
        return " ".join(parts).strip()

    @staticmethod
    def _record_to_data(record: Dict[str, Any], *, is_sync: int = 0, drug_type: str = "") -> Optional[Dict[str, Any]]:
        """将合并后的单条 dict 转为 model kwargs;pridCODE 为空返回 None."""
        prid_code = CDEPriorityRepository._scalar_str(record.get("pridCODE"))
        if not prid_code:
            return None

        paid_code_hex = CDEPriorityRepository._scalar_str(record.get("paidCODE"))
        paid_raw = record.get("paid")
        paid_code = paid_code_hex or (CDEPriorityRepository._scalar_str(paid_raw) if paid_raw is not None else "")

        return {
            "accept_id": CDEPriorityRepository._scalar_str(record.get("acceptid")),
            "drug_name": CDEPriorityRepository._scalar_str(record.get("drgnamecn")),
            "drug_type": drug_type or CDEPriorityRepository._scalar_str(record.get("drugtype")),
            "registrant": CDEPriorityRepository._scalar_str(record.get("company")),
            "acceptance_date": CDEPriorityRepository._scalar_str(record.get("createdate")),
            "application_date": CDEPriorityRepository._scalar_str(record.get("applyDate")),
            "publicity_date": CDEPriorityRepository._scalar_str(record.get("noticeDate")),
            "status": CDEPriorityRepository._notice_type_label(record.get("noticeType")),
            "is_rare_disease": CDEPriorityRepository._scalar_str(record.get("rareDiseaseDrug")),
            "dosage_form": CDEPriorityRepository._scalar_str(record.get("dosecn")),
            "specification": CDEPriorityRepository._scalar_str(record.get("formcn")),
            "indication": CDEPriorityRepository._scalar_str(record.get("instruction")),
            "reason": CDEPriorityRepository._build_reason(record),
            "paid_code": paid_code,
            "prid_code": prid_code,
            "acceptid_code": CDEPriorityRepository._scalar_str(record.get("acceptidCODE")),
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
        """按 ``prid_code`` 批量插入或更新优先审评记录.

        Args:
            records: 每条为列表与详情合并后的 dict
            is_sync: 写入 ``is_sync`` 列默认 0

        Returns:
            ``(written, skipped)``
        """
        raw_codes = [CDEPriorityRepository._scalar_str(r.get("acceptidCODE")) for r in records]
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

        return self.batch_upsert(data_list, unique_keys=["prid_code"])
