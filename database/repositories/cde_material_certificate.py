"""cde_material_certificate -- Repository

药用辅料登记按 registration_number 唯一 upsert

迁移自 ``apps/cde/database/cde_material_certificate.py``

"""

from typing import Any, Optional

from database.models import CDEMaterialCertificate
from database.repositories.base import BaseRepository


class CDEMaterialCertificateRepository(BaseRepository[CDEMaterialCertificate]):
    model = CDEMaterialCertificate

    def get_by_registration_number(self, reg: str) -> Optional[CDEMaterialCertificate]:
        """按注册证号查询单条证书记录。"""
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
            "province": str(record.get("province") or "").strip(),
            "remarks": str(record.get("memo") or "").strip(),
        }

    def upsert_batch(
        self,
        records: list[dict[str, Any]],
    ) -> tuple[int, int]:
        data_list = [self._record_to_data(r) for r in records]
        return self.batch_upsert(data_list, unique_keys=["registration_number"])
