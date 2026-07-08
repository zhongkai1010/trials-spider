"""cde_trial_drug -- Repository

试验药明细按 (registration_number, drug_name, generic_name_cn, product_name, dosage_form, specification) 唯一 upsert

迁移自 ``apps/cde_trial/database/cde_trial_drug.py``

"""

from __future__ import annotations

from sqlalchemy import func

from database.models import CDETrialDrug
from database.repositories.base import BaseRepository


def _strip_str(v: str | None) -> str:
    return (v if v is not None else "").strip()


class CDETrialDrugRepository(BaseRepository[CDETrialDrug]):
    model = CDETrialDrug

    def get_all_id_bounds(self) -> tuple[int, int] | None:
        """获取全部记录的最小和最大 id."""
        min_id, max_id = self.session.query(func.min(self.model.id), func.max(self.model.id)).one()
        if min_id is None or max_id is None:
            return None
        return int(min_id), int(max_id)

    def count_all_id_range(self, min_id: int, max_id: int) -> int:
        """统计指定 id 区间内的真实记录数."""
        return (
            self.session.query(self.model)
            .filter(
                self.model.id >= min_id,
                self.model.id <= max_id,
            )
            .count()
        )

    def fetch_entities_id_window(
        self,
        *,
        min_id: int,
        max_id: int,
        after_id: int,
        limit: int,
    ) -> list[CDETrialDrug]:
        """按 id keyset 窗口读取 ORM 记录."""
        return (
            self.session.query(self.model)
            .filter(
                self.model.id >= min_id,
                self.model.id <= max_id,
                self.model.id > after_id,
            )
            .order_by(self.model.id)
            .limit(limit)
            .all()
        )

    def list_by_registration_number(self, reg: str) -> list[CDETrialDrug]:
        """按登记号查询试验药物列表。"""
        return self.list_by(registration_number=reg, limit=-1)

    def count_by_registration_number(self, reg: str) -> int:
        """统计指定登记号的试验药明细条数."""
        rn = (reg or "").strip()
        if not rn:
            return 0
        return self.count(registration_number=rn)

    def count_by_registration_numbers(self, regs: list[str]) -> dict[str, int]:
        """批量统计多个登记号的试验药明细条数。"""
        registration_numbers = [reg.strip() for reg in regs if (reg or "").strip()]
        if not registration_numbers:
            return {}
        rows = (
            self.session.query(self.model.registration_number, func.count())
            .filter(self.model.registration_number.in_(registration_numbers))
            .group_by(self.model.registration_number)
            .all()
        )
        return {str(reg): int(count or 0) for reg, count in rows}

    def upsert_record(
        self,
        registration_number: str,
        drug_name: str | None,
        drug_type: str | None,
        indication: str | None,
        generic_name_cn: str,
        generic_name_en: str,
        product_name: str,
        dosage_form: str,
        specification: str,
        dosage_usage: str,
        treatment_duration: str,
        *,
        commit: bool = True,
    ) -> None:
        """按唯一约束 upsert 试验药明细.

        Args:
            registration_number: 登记号
            commit: 是否自动提交
        """
        rn = (registration_number or "").strip()
        if not rn:
            return

        data = dict(
            registration_number=rn,
            drug_name=_strip_str(drug_name),
            drug_type=_strip_str(drug_type),
            indication=_strip_str(indication),
            generic_name_cn=_strip_str(generic_name_cn),
            generic_name_en=_strip_str(generic_name_en),
            product_name=_strip_str(product_name),
            dosage_form=_strip_str(dosage_form),
            specification=_strip_str(specification),
            dosage_usage=_strip_str(dosage_usage),
            treatment_duration=_strip_str(treatment_duration),
        )
        unique_keys = [
            "registration_number",
            "drug_name",
            "generic_name_cn",
            "product_name",
            "dosage_form",
            "specification",
        ]
        self.batch_upsert([data], unique_keys=unique_keys, commit=commit)
