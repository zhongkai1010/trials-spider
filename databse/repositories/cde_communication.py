"""cde_communication -- Repository

沟通交流任务公示按 application_number 唯一 upsert。

迁移自 ``apps/cde/database/cde_consultation.py``。
"""

from typing import Any, Dict, List, Optional, Tuple

from databse.models import CDECommunication
from databse.repositories.base import BaseRepository


class CDECommunicationRepository(BaseRepository[CDECommunication]):
    model = CDECommunication

    def get_by_application_number(self, num: str) -> Optional[CDECommunication]:
        return self.get_or_none(application_number=num)

    # ── 批量 upsert ──

    @staticmethod
    def _first_str(record: Dict[str, Any], keys: Tuple[str, ...]) -> str:
        """按候选键顺序取第一个非空字符串。"""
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
        """将 API record 转为 model kwargs；无有效 subcode 返回 None。"""
        application_number = str(record.get("subcode") or "").strip()
        if not application_number:
            return None
        return {
            "application_number": application_number,
            "applicant_unit": str(record.get("companyName") or "").strip(),
            "meeting_type": str(record.get("appType") or "").strip(),
            "received_time": str(record.get("receiveTime") or "").strip(),
            "current_status": str(record.get("nowstate") or "").strip(),
            "is_sync": 1 if int(is_sync) == 1 else 0,
        }

    def upsert_batch(
        self,
        records: List[Dict[str, Any]],
        *,
        is_sync: int = 0,
    ) -> Tuple[int, int]:
        """按 ``application_number`` 批量插入或更新沟通交流记录。

        Args:
            records: 接口 ``data.records`` 列表。
            is_sync: 写入 ``is_sync`` 列，默认 0。

        Returns:
            ``(written, skipped)``。
        """
        data_list = [self._record_to_data(r, is_sync=is_sync) for r in records]
        return self.batch_upsert(data_list, unique_keys=["application_number"])
