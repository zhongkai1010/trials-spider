"""cfdi_specialty -- Repository

CFDI 备案专业统计与维护。
"""

from __future__ import annotations

from sqlalchemy import func

from database.models import CFDIInvestigator, CFDISpecialty
from database.repositories.base import BaseRepository

_DRUG_REGISTRATION_MARKER = "药临床机构备"
_DEVICE_REGISTRATION_MARKER = "械临机构备"
_COUNT_FIELDS = (
    "institution_count",
    "drug_institution_count",
    "device_institution_count",
    "investigator_count",
    "drug_investigator_count",
    "device_investigator_count",
)


class CFDISpecialtyRepository(BaseRepository[CFDISpecialty]):
    """CFDI 备案专业表 Repository。"""

    model = CFDISpecialty

    def count_specialties(self) -> int:
        """统计备案专业目录行数。

        Returns:
            专业目录总数。
        """
        return self.count_all()

    def list_all_specialties(self) -> list[CFDISpecialty]:
        """查询全量备案专业目录。

        Returns:
            按排序号和主键排序的专业记录列表。
        """
        return (
            self.session.query(self.model)
            .order_by(self.model.sort_order, self.model.id)
            .all()
        )

    def calculate_counts_by_full_names(self, full_names: list[str]) -> dict[str, int]:
        """按完整专业名称精确统计机构与研究者数量。

        Args:
            full_names: 与 ``cfdi_investigator.specialty_name`` 对齐的完整专业名称列表。

        Returns:
            六个统计字段的数量字典。
        """
        normalized_names = sorted({name.strip() for name in full_names if name.strip()})
        # 没有可统计专业时直接返回零值，避免生成空 IN 条件
        if not normalized_names:
            return {field: 0 for field in _COUNT_FIELDS}

        registration_col = CFDIInvestigator.registration_number
        base_conds = [CFDIInvestigator.specialty_name.in_(normalized_names)]
        institution_count = (
            self.session.query(func.count(func.distinct(registration_col)))
            .filter(*base_conds)
            .scalar()
            or 0
        )
        drug_institution_count = (
            self.session.query(func.count(func.distinct(registration_col)))
            .filter(*base_conds, registration_col.startswith(_DRUG_REGISTRATION_MARKER))
            .scalar()
            or 0
        )
        device_institution_count = (
            self.session.query(func.count(func.distinct(registration_col)))
            .filter(*base_conds, registration_col.startswith(_DEVICE_REGISTRATION_MARKER))
            .scalar()
            or 0
        )
        investigator_count = (
            self.session.query(func.count(CFDIInvestigator.id))
            .filter(*base_conds)
            .scalar()
            or 0
        )
        drug_investigator_count = (
            self.session.query(func.count(CFDIInvestigator.id))
            .filter(*base_conds, registration_col.startswith(_DRUG_REGISTRATION_MARKER))
            .scalar()
            or 0
        )
        device_investigator_count = (
            self.session.query(func.count(CFDIInvestigator.id))
            .filter(*base_conds, registration_col.startswith(_DEVICE_REGISTRATION_MARKER))
            .scalar()
            or 0
        )
        return {
            "institution_count": institution_count,
            "drug_institution_count": drug_institution_count,
            "device_institution_count": device_institution_count,
            "investigator_count": investigator_count,
            "drug_investigator_count": drug_investigator_count,
            "device_investigator_count": device_investigator_count,
        }

    def update_specialty_counts(
        self,
        specialty: CFDISpecialty,
        counts: dict[str, int],
        *,
        commit: bool = False,
    ) -> None:
        """更新备案专业的六个统计字段。

        Args:
            specialty: 待更新的专业记录。
            counts: 六个统计字段的新值。
            commit: 是否立即提交，默认由调用方统一提交。
        """
        # 仅更新统计字段，避免影响专业基础目录字段
        for field in _COUNT_FIELDS:
            setattr(specialty, field, counts.get(field, 0))
        self._finalize(commit=commit)
