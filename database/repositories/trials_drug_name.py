"""trials_drug_name -- Repository

药品名称汇总表按 (name, third_party_id, source) upsert
"""

from __future__ import annotations

from typing import Any

from database.models import TrialDrugName
from database.repositories.base import BaseRepository


class TrialsDrugNameRepository(BaseRepository[TrialDrugName]):
    """药品名称汇总表 Repository."""

    model = TrialDrugName

    def get_or_none_by_key(
        self,
        name: str,
        third_party_id: str,
        source: str,
    ) -> TrialDrugName | None:
        """按业务唯一键查询记录.

        Args:
            name: 药品名称
            third_party_id: 第三方数据源 ID
            source: 来源标识

        Returns:
            匹配的模型实例，或 None
        """
        return self.get_or_none(name=name, third_party_id=third_party_id, source=source)

    def count_all_non_manual(self) -> int:
        """统计 is_manual=0 的记录总数.

        Returns:
            非手动记录总数
        """
        return self.session.query(self.model).filter(self.model.is_manual == 0).count()

    def count_candidates(self, *, category: str, is_manual: int = 0) -> int:
        """按 category 和 is_manual 统计候选记录总数.

        Args:
            category: 语言分类（cn_pure/eng_pure/cn_eng_mixed 等）
            is_manual: 是否手动录入（0/1），默认 0

        Returns:
            符合条件的记录总数
        """
        return (
            self.session.query(self.model)
            .filter(self.model.category == category, self.model.is_manual == is_manual)
            .count()
        )

    def fetch_non_manual_entities_range(
        self,
        offset: int,
        limit: int,
    ) -> list[TrialDrugName]:
        """分页查询 is_manual=0 的 ORM 实体（内存中修改后批量提交）.

        Args:
            offset: 偏移量（从 0 开始）
            limit: 每页条数

        Returns:
            ``TrialDrugName`` 实体列表，按 id 升序
        """
        return (
            self.session.query(self.model)
            .filter(self.model.is_manual == 0)
            .order_by(self.model.id)
            .offset(offset)
            .limit(limit)
            .all()
        )

    def fetch_candidate_entities_range(
        self,
        offset: int,
        limit: int,
        *,
        category: str,
        is_manual: int = 0,
    ) -> list[TrialDrugName]:
        """按 category 分页查询 ORM 实体（内存中修改后批量提交）.

        Args:
            offset: 偏移量（从 0 开始）
            limit: 每页条数
            category: 语言分类
            is_manual: 是否手动录入（0/1），默认 0

        Returns:
            ``TrialDrugName`` 实体列表，按 id 升序
        """
        return (
            self.session.query(self.model)
            .filter(self.model.category == category, self.model.is_manual == is_manual)
            .order_by(self.model.id)
            .offset(offset)
            .limit(limit)
            .all()
        )

    def fetch_all_non_manual_range(
        self,
        offset: int,
        limit: int,
    ) -> list[dict[str, Any]]:
        """分页查询 is_manual=0 的记录.

        Args:
            offset: 偏移量（从 0 开始）
            limit: 每页条数

        Returns:
            字典列表，每条包含 id、name 和 clean_name 字段
        """
        rows = (
            self.session.query(self.model)
            .filter(self.model.is_manual == 0)
            .order_by(self.model.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
            }
            for r in rows
        ]

    def fetch_all_candidates(self) -> list[dict[str, Any]]:
        """查询所有已清洗的候选记录（is_manual=0 且 clean_name 非空）.

        用于 9_group_merge 分组聚合。
        按 clean_name、id 升序排列。

        Returns:
            字典列表，每条包含 clean_name/name/source/third_party_id
        """
        rows = (
            self.session.query(self.model)
            .filter(
                self.model.is_manual == 0,
                self.model.clean_name.isnot(None),
                self.model.clean_name != "",
            )
            .order_by(self.model.clean_name, self.model.id)
            .all()
        )
        return [
            {
                "clean_name": str(getattr(r, "clean_name") or "").strip(),
                "name": str(getattr(r, "name") or "").strip(),
                "source": str(getattr(r, "source") or "").strip(),
                "third_party_id": str(getattr(r, "third_party_id") or "").strip(),
            }
            for r in rows
        ]

    def update_match_result(
        self,
        record_id: int,
        *,
        new_clean_name: str,
        drug_type: str | None = None,
        dosage_form: str | None = None,
        specification: str | None = None,
        is_manual: int = 1,
    ) -> bool:
        """回写 cn_match 匹配结果.

        Args:
            record_id: 记录主键 id
            new_clean_name: 匹配后的 clean_name
            drug_type: 药品类型
            dosage_form: 剂型
            specification: 规格
            is_manual: 是否手动录入标记

        Returns:
            更新成功返回 True，记录不存在返回 False
        """
        row = self.session.query(self.model).filter(self.model.id == record_id).first()
        if not row:
            return False
        setattr(row, "clean_name", new_clean_name)
        if drug_type is not None:
            setattr(row, "drug_type", drug_type)
        if dosage_form is not None:
            setattr(row, "dosage_form", dosage_form)
        if specification is not None:
            setattr(row, "specification", specification)
        setattr(row, "is_manual", is_manual)
        self._finalize(commit=True)
        return True

    def update_clean_name_and_category(
        self,
        record_id: int,
        new_clean_name: str,
        new_category: str,
    ) -> None:
        """更新 clean_name 和 category.

        Args:
            record_id: 记录主键 id
            new_clean_name: 新的清洗后名称
            new_category: 新的语言分类
        """
        row = self.session.query(self.model).filter(self.model.id == record_id).first()
        if row:
            setattr(row, "clean_name", new_clean_name)
            setattr(row, "category", new_category)
            self._finalize(commit=True)

    def upsert(
        self,
        name: str,
        third_party_id: str,
        source: str,
        *,
        category: str | None = None,
        drug_type: str | None = None,
        dosage_form: str | None = None,
        specification: str | None = None,
        registration_class: str | None = None,
        company_name: str | None = None,
        event_date: str | None = None,
        event_summary: str | None = None,
        is_manual: int = 0,
    ) -> str:
        """按 (name, third_party_id, source) upsert 药品名称.

        存在且 is_manual=1 则不覆盖手动数据；存在时更新可变字段，否则新增。

        Args:
            name: 药品名称
            third_party_id: 第三方数据源 ID
            source: 来源标识
            category: 语言分类
            drug_type: 药品类型
            dosage_form: 剂型
            specification: 规格
            registration_class: 注册分类
            company_name: 关联企业名称
            event_date: 事件日期
            event_summary: 事件摘要
            is_manual: 是否手动录入

        Returns:
            "inserted" 表示新增，"updated" 表示更新，"skipped" 表示跳过
        """
        n = (name or "").strip()
        tpid = (third_party_id or "").strip()
        src = (source or "").strip()
        if not n or not src:
            return "skipped"

        existing = self.get_or_none(name=n, third_party_id=tpid, source=src)
        update_fields: dict[str, Any] = {
            "category": category,
            "drug_type": drug_type,
            "dosage_form": dosage_form,
            "specification": specification,
            "registration_class": registration_class,
            "company_name": company_name,
            "event_date": event_date,
            "event_summary": event_summary,
        }

        if existing:
            if int(getattr(existing, "is_manual") or 0):
                return "skipped"
            for field, value in update_fields.items():
                if value is not None:
                    setattr(existing, field, value)
            setattr(existing, "is_manual", is_manual)
            self._finalize(commit=True)
            return "updated"

        self.session.add(
            self.model(
                name=n,
                clean_name=n,
                third_party_id=tpid,
                source=src,
                category=category,
                drug_type=drug_type,
                dosage_form=dosage_form,
                specification=specification,
                registration_class=registration_class,
                company_name=company_name,
                event_date=event_date,
                event_summary=event_summary,
                is_manual=is_manual,
            )
        )
        self._finalize(commit=True)
        return "inserted"

    def batch_upsert(
        self,
        records: list[dict[str, Any]],
        *,
        is_manual: int = 0,
    ) -> int:
        """批量 upsert 药品名称，所有记录在单个事务中提交.

        Args:
            records: 记录字典列表
            is_manual: 是否手动录入

        Returns:
            成功 upsert 的记录数
        """
        if not records:
            return 0
        count = 0
        for rec in records:
            result = self.upsert(
                name=str(rec.get("name") or ""),
                third_party_id=str(rec.get("third_party_id") or ""),
                source=str(rec.get("source") or ""),
                category=rec.get("category"),
                drug_type=rec.get("drug_type"),
                dosage_form=rec.get("dosage_form"),
                specification=rec.get("specification"),
                registration_class=rec.get("registration_class"),
                company_name=rec.get("company_name"),
                event_date=rec.get("event_date"),
                event_summary=rec.get("event_summary"),
                is_manual=is_manual,
            )
            if result in ("inserted", "updated"):
                count += 1
        return count
