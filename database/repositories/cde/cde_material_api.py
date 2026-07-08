"""cde_material_api -- Repository

原料药登记按 registration_number 唯一 upsert

迁移自 ``apps/cde/database/cde_material_api.py``

"""

from typing import Any, Optional

from database.models import CDEMaterialApi
from database.repositories.base import BaseRepository


class CDEMaterialApiRepository(BaseRepository[CDEMaterialApi]):
    model = CDEMaterialApi

    def get_by_registration_number(self, reg: str) -> Optional[CDEMaterialApi]:
        """按注册证号查询单条原料药记录。"""
        return self.get_or_none(registration_number=reg)

    @staticmethod
    def _record_to_data(record: dict[str, Any]) -> Optional[dict[str, Any]]:
        """将 API record 转为 model kwargs;登记号为空返回 None."""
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
        }

    def upsert_batch(
        self,
        records: list[dict[str, Any]],
    ) -> tuple[int, int]:
        """按登记号批量插入或更新原料药登记列表记录.

        Args:
            records: ``getYfbListHc`` 返回的 ``records`` 列表.

        Returns:
            ``(written, skipped)``.
        """
        data_list = [self._record_to_data(r) for r in records]

        return self.batch_upsert(data_list, unique_keys=["registration_number"])
