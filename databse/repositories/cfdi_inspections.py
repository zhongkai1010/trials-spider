"""cfdi_inspections -- Repository

监督检查信息按 (registration_number, inspection_date, inspection_category) 唯一 upsert

迁移自 ``apps/cfdi/database/cfdi_inspections.py``

"""

from typing import Dict, List, Optional, Tuple

from databse.models import CFDIInstitution, CFDIInspection
from databse.repositories.base import BaseRepository


class CFDIInspectionsRepository(BaseRepository[CFDIInspection]):
    model = CFDIInspection

    def list_by_registration_number(self, reg: str) -> List[CFDIInspection]:

        return self.list_by(registration_number=reg, limit=-1)

    def upsert_batch(
        self,
        registration_number: str,
        institution_name: str,
        inspections_data: List[Dict[str, str]],
        *,
        is_sync: int = 0,
    ) -> int:
        """插入或更新监督检查明细数据.

        Args:
            registration_number: 备案号
            institution_name: 机构名称
            inspections_data: 监督检查数据列表每项含 检查日期/检查类别/监督检查结果/处理情况
            is_sync: 同步标记

        Returns:
            插入/更新的记录数
        """
        if not inspections_data:
            return 0
        count = 0

        for item in inspections_data:
            inspection_date = str(item.get("检查日期") or "").strip()

            if not inspection_date:
                continue
            data = dict(
                registration_number=registration_number,
                institution_name=institution_name,
                inspection_date=inspection_date,
                inspection_category=str(item.get("检查类别") or "").strip(),
                inspection_result=str(item.get("监督检查结果") or "").strip(),
                handling_status=str(item.get("处理情况") or "").strip(),
                is_sync=1 if int(is_sync) == 1 else 0,
            )
            w, _ = self.batch_upsert(
                [data],
                unique_keys=["registration_number", "inspection_date", "inspection_category"],
            )
            count += w

        return count

    def list_institutions_with_inspections(self) -> List[Tuple[str, str, str]]:
        """查询含监督检查 JSON 且已解析的机构记录."""
        rows = (
            self.session.query(CFDIInstitution)
            .filter(
                CFDIInstitution.supervision_inspection_info.isnot(None),
                CFDIInstitution.supervision_inspection_info != "",
                CFDIInstitution.is_parsed == 1,
            )
            .all()
        )
        return [
            (
                str(r.registration_number or ""),
                str(r.institution_name or ""),
                str(r.supervision_inspection_info or ""),
            )
            for r in rows
        ]

    def sync_from_json(
        self,
        registration_number: str,
        institution_name: str,
        json_data: Optional[str],
    ) -> int:
        """从 JSON 字符串同步监督检查数据."""
        if not json_data or not json_data.strip():
            return 0

        import json

        try:
            inspections_list = json.loads(json_data)

            if not isinstance(inspections_list, list):
                return 0

            return self.upsert_batch(registration_number, institution_name, inspections_list)

        except (json.JSONDecodeError, ValueError) as e:
            raise ValueError(f"解析监督检查 JSON 数据失败: {e}") from e
