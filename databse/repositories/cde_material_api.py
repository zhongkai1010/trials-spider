"""cde_material_api -- Repository

原料药登记按 registration_number 唯一 upsert。

迁移自 ``apps/cde/database/cde_material_api.py``。
"""

from typing import Any, Dict, List, Optional, Tuple

from databse.models import CDEMaterialApi
from databse.repositories.base import BaseRepository


class CDEMaterialApiRepository(BaseRepository[CDEMaterialApi]):
    model = CDEMaterialApi

    def get_by_registration_number(self, reg: str) -> Optional[CDEMaterialApi]:
        return self.get_or_none(registration_number=reg)

    # ── 批量 upsert ──

    @staticmethod
    def _record_to_data(record: Dict[str, Any], *, is_sync: int = 0) -> Optional[Dict[str, Any]]:
        """将 API record 转为 model kwargs；登记号为空返回 None。"""
        registration_number = str(record.get("djh") or "").strip()
        if not registration_number:
            return None
        return {
            "registration_number": registration_number,
            "variety_name": str(record.get("drgnamecn") or "").strip(),
            "company_name": str(record.get("company") or "").strip(),
            "company_address": str(record.get("regaddress") or "").strip(),
            "product_source": str(record.get("source") or "").strip(),
            "package_spec": str(record.get("packageform") or "").strip(),
            "specification": str(record.get("specification") or "").strip(),
            "update_date": str(record.get("updatedate") or "").strip(),
            "co_review_with_preparation_result": str(record.get("glypzjspqk") or "").strip(),
            "validity_period": str(record.get("wjYxq") or "").strip(),
            "remarks": str(record.get("memo") or "").strip(),
            "is_sync": 1 if int(is_sync) == 1 else 0,
        }

    def upsert_batch(
        self,
        records: List[Dict[str, Any]],
        *,
        is_sync: int = 0,
    ) -> Tuple[int, int]:
        """按登记号批量插入或更新原料药登记列表记录。

        Args:
            records: ``getYfbListHc`` 返回的 ``records`` 列表。
            is_sync: 写入 ``is_sync`` 列，默认 0。

        Returns:
            ``(written, skipped)``。
        """
        data_list = [self._record_to_data(r, is_sync=is_sync) for r in records]
        return self.batch_upsert(data_list, unique_keys=["registration_number"])
