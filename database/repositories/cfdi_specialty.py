"""cfdi_specialty -- Repository

CFDI 备案专业统计与维护。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, or_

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
_UPDATE_FIELDS = (
    "parent_specialty_code",
    "specialty_level",
    "specialty_name",
    "full_name",
    "status_code",
    "source_pk_id",
    "source_work_id",
    "sort_order",
)


class CFDISpecialtyRepository(BaseRepository[CFDISpecialty]):
    """CFDI 备案专业表 Repository。"""

    model = CFDISpecialty

    def upsert_many(self, rows: list[dict[str, Any]], batch_size: int = 500) -> tuple[int, int]:
        """按 ``specialty_code`` 唯一 upsert，分批提交，单批失败逐条回退。

        更新已有记录时仅覆盖目录字段，保留六个统计字段。

        Args:
            rows: 待写入记录列表。
            batch_size: 每批提交条数。

        Returns:
            ``(新增条数, 更新条数)``。
        """
        if not rows:
            return 0, 0

        # 预加载已有 specialty_code，避免逐条查询
        existing_codes: set[str] = {code for (code,) in self.session.query(self.model.specialty_code).all()}

        def _process_batch(batch: list[dict[str, Any]]) -> tuple[int, int]:
            inserted, updated = 0, 0
            for row in batch:
                specialty_code = (row.get("specialty_code") or "").strip()
                if not specialty_code:
                    continue
                if specialty_code in existing_codes:
                    existing = self.get_or_none(specialty_code=specialty_code)
                    if existing is not None:
                        for field in _UPDATE_FIELDS:
                            if field in row:
                                setattr(existing, field, row[field])
                        updated += 1
                    continue
                self.session.add(
                    self.model(
                        specialty_code=specialty_code,
                        parent_specialty_code=row.get("parent_specialty_code") or "0",
                        specialty_level=row.get("specialty_level") or 0,
                        specialty_name=row.get("specialty_name") or "",
                        full_name=row.get("full_name") or "",
                        status_code=row.get("status_code") or "1",
                        source_pk_id=row.get("source_pk_id"),
                        source_work_id=row.get("source_work_id"),
                        sort_order=row.get("sort_order") or 0,
                        institution_count=row.get("institution_count") or 0,
                        drug_institution_count=row.get("drug_institution_count") or 0,
                        device_institution_count=row.get("device_institution_count") or 0,
                        investigator_count=row.get("investigator_count") or 0,
                        drug_investigator_count=row.get("drug_investigator_count") or 0,
                        device_investigator_count=row.get("device_investigator_count") or 0,
                    )
                )
                existing_codes.add(specialty_code)
                inserted += 1
            return inserted, updated

        total_inserted, total_updated = 0, 0
        # 分批提交，单批失败时逐条回退
        for start in range(0, len(rows), batch_size):
            batch = rows[start : start + batch_size]
            try:
                inserted, updated = _process_batch(batch)
                self._finalize(commit=True)
                total_inserted += inserted
                total_updated += updated
            except Exception:
                for row in batch:
                    try:
                        inserted, updated = _process_batch([row])
                        self._finalize(commit=True)
                        total_inserted += inserted
                        total_updated += updated
                    except Exception:
                        pass
        return total_inserted, total_updated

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

    @staticmethod
    def _build_specialty_name_prefix_filter(specialty_full_names: list[str]):
        """构建完整专业名称前缀匹配条件。

        匹配 ``specialty_name = full_name`` 或 ``specialty_name LIKE full_name || '-%'``，
        避免 ``民族医学科-藏`` 误匹配 ``民族医学科-藏医学``。

        Args:
            specialty_full_names: 完整专业名称列表。

        Returns:
            SQLAlchemy OR 条件；无可匹配名称时返回 ``None``。
        """
        conditions = []
        for name in specialty_full_names:
            normalized = name.strip()
            if not normalized:
                continue
            escaped = normalized.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            conditions.append(CFDIInvestigator.specialty_name == normalized)
            conditions.append(CFDIInvestigator.specialty_name.like(f"{escaped}-%", escape="\\"))
        if not conditions:
            return None
        return or_(*conditions)

    def calculate_counts_by_full_names(self, full_names: list[str]) -> dict[str, int]:
        """按完整专业名称前缀统计机构与研究者数量。

        Args:
            full_names: 与 ``cfdi_investigator.specialty_name`` 对齐的完整专业名称列表。

        Returns:
            六个统计字段的数量字典。
        """
        normalized_names = sorted({name.strip() for name in full_names if name.strip()})
        prefix_filter = self._build_specialty_name_prefix_filter(normalized_names)
        # 没有可统计专业时直接返回零值，避免生成空匹配条件
        if prefix_filter is None:
            return {field: 0 for field in _COUNT_FIELDS}

        registration_col = CFDIInvestigator.registration_number
        base_conds = [prefix_filter]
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
