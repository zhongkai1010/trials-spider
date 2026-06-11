"""trials_ethic_committee_approval -- Repository

伦理委员会审批汇总表按 (name, third_party_id, source) upsert
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from database.models import TrialEthicCommitteeApproval
from database.repositories.base import BaseRepository

_ID_CHUNK_SIZE = 300


def _chunked_ids(ids: list[int], size: int = _ID_CHUNK_SIZE) -> list[list[int]]:
    """按 SQLite 参数限制切分 id 列表。"""
    return [ids[start : start + size] for start in range(0, len(ids), size)]


class TrialsEthicCommitteeApprovalRepository(BaseRepository[TrialEthicCommitteeApproval]):
    model = TrialEthicCommitteeApproval

    def count_candidates(self, *, category: str, is_manual: int = 0) -> int:
        """按 category 和 is_manual 统计候选记录总数.

        Args:
            category: 语言分类（cn_pure/eng_pure/cn_eng_mixed 等）
            is_manual: 是否手动录入（0/1），默认 0

        Returns:
            符合条件的记录总数
        """
        return self.session.query(self.model).filter(self.model.category == category, self.model.is_manual == is_manual).count()

    def count_all_non_manual(self) -> int:
        """统计 is_manual=0 的记录总数.

        查询 trials_ethic_committee_approval 表中 is_manual == 0 的记录数。

        Returns:
            非手动记录总数
        """
        return self.session.query(self.model).filter(self.model.is_manual == 0).count()

    def fetch_candidates_range(
        self,
        offset: int,
        limit: int,
        *,
        category: str,
        is_manual: int = 0,
    ) -> list[dict[str, Any]]:
        """按条件分页查询候选记录.

        Args:
            offset: 偏移量（从 0 开始）
            limit: 每页条数
            category: 语言分类
            is_manual: 是否手动录入（0/1），默认 0

        Returns:
            字典列表，每条包含 id/name/clean_name/category/source/third_party_id/is_manual
        """
        rows = self.session.query(self.model).filter(self.model.category == category, self.model.is_manual == is_manual).order_by(self.model.id).offset(offset).limit(limit).all()
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
                "category": str(getattr(r, "category") or ""),
                "source": str(getattr(r, "source") or ""),
                "third_party_id": str(getattr(r, "third_party_id") or ""),
                "is_manual": int(getattr(r, "is_manual") or 0),
            }
            for r in rows
        ]

    def fetch_candidate_ids(self, *, category: str, is_manual: int = 0) -> list[int]:
        """查询指定 category 的稳定候选 ID 列表.

        先固定 ID 集合，再在线程中按 ID 读取和更新，避免边更新 category
        边使用 OFFSET 分页导致跳行。
        """
        rows = (
            self.session.query(self.model.id)
            .filter(self.model.category == category, self.model.is_manual == is_manual)
            .order_by(self.model.id)
            .all()
        )
        return [int(row[0]) for row in rows if row[0] is not None]

    def fetch_all_non_manual_ids(self) -> list[int]:
        """查询 is_manual=0 的稳定候选 ID 列表."""
        rows = self.session.query(self.model.id).filter(self.model.is_manual == 0).order_by(self.model.id).all()
        return [int(row[0]) for row in rows if row[0] is not None]

    def fetch_by_ids(self, ids: list[int]) -> list[dict[str, Any]]:
        """按 ID 列表查询记录，保持按 id 升序返回."""
        if not ids:
            return []
        rows = []
        for chunk in _chunked_ids(ids):
            rows.extend(
                self.session.query(self.model)
                .filter(self.model.id.in_(chunk))
                .order_by(self.model.id)
                .all()
            )
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
                "category": str(getattr(r, "category") or ""),
                "source": str(getattr(r, "source") or ""),
                "third_party_id": str(getattr(r, "third_party_id") or ""),
                "is_manual": int(getattr(r, "is_manual") or 0),
            }
            for r in rows
        ]

    def fetch_all_candidates(self) -> list[dict[str, Any]]:
        """查询所有已清洗的候选记录（is_manual=0 且 clean_name 非空）.

        用于 8_group_merge 分组聚合。
        按 clean_name、id 升序排列。

        Returns:
            字典列表，每条包含 id/name/clean_name/contact_name/contact_phone/contact_email/contact_address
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
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or "").strip(),
                "contact_name": str(getattr(r, "contact_name") or "").strip(),
                "contact_phone": str(getattr(r, "contact_phone") or "").strip(),
                "contact_email": str(getattr(r, "contact_email") or "").strip(),
                "contact_address": str(getattr(r, "contact_address") or "").strip(),
            }
            for r in rows
        ]

    def fetch_all_non_manual_range(
        self,
        offset: int,
        limit: int,
    ) -> list[dict[str, Any]]:
        """分页查询 is_manual=0 的记录.

        按 id 升序分页查询 is_manual=0 的记录。
        用于 10_match_ethic 多线程分页处理。

        Args:
            offset: 偏移量（从 0 开始）
            limit: 每页条数

        Returns:
            字典列表，每条包含 id、name 和 clean_name 字段
        """
        rows = self.session.query(self.model).filter(self.model.is_manual == 0).order_by(self.model.id).offset(offset).limit(limit).all()
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
            }
            for r in rows
        ]

    def update_name_clean_name(self, record_id: int, clean_name: str) -> None:
        """更新 clean_name 字段.

        按主键 id 查询记录，仅更新 clean_name 字段并提交事务。

        Args:
            record_id: 记录主键 id
            clean_name: 新的清洗后名称
        """
        inst = self.session.get(self.model, record_id)
        if inst:
            setattr(inst, "clean_name", clean_name)
            self._finalize(commit=True)

    def batch_update_clean_name(self, updates: list[dict[str, Any]]) -> int:
        """批量更新 clean_name，单事务提交.

        Args:
            updates: 每项包含 id、clean_name。

        Returns:
            实际写入的记录数。
        """
        rows = [
            {"id": int(row["id"]), "clean_name": str(row.get("clean_name") or "")}
            for row in updates
            if row.get("id")
        ]
        if not rows:
            return 0
        self.session.bulk_update_mappings(self.model, rows)
        self._finalize(commit=True)
        return len(rows)

    def update_clean_name_and_set_manual(self, record_id: int, clean_name: str) -> None:
        """更新 clean_name 并标记 is_manual=1.

        按主键 id 查询记录，更新 clean_name 字段并将 is_manual 置为 1，
        然后提交事务。

        Args:
            record_id: 记录主键 id
            clean_name: 新的清洗后名称
        """
        inst = self.session.get(self.model, record_id)
        if inst:
            setattr(inst, "clean_name", clean_name)
            setattr(inst, "is_manual", 1)
            self._finalize(commit=True)

    def batch_update_clean_name_and_set_manual(self, updates: list[dict[str, Any]]) -> int:
        """批量更新 clean_name；``mark_manual=True`` 时同时将 is_manual 置 1."""
        rows: list[dict[str, Any]] = []
        for row in updates:
            if not row.get("id"):
                continue
            item: dict[str, Any] = {
                "id": int(row["id"]),
                "clean_name": str(row.get("clean_name") or ""),
            }
            if int(row.get("mark_manual") or 0):
                item["is_manual"] = 1
            rows.append(item)
        if not rows:
            return 0
        self.session.bulk_update_mappings(self.model, rows)
        self._finalize(commit=True)
        return len(rows)

    def update_clean_name_and_category(self, record_id: int, clean_name: str, category: str) -> None:
        """更新 clean_name 和 category 字段.

        按主键 id 查询记录，同时更新 clean_name 和 category 并提交事务。
        用于清洗 worker 中 name 类型发生变化时同步更新。

        Args:
            record_id: 记录主键 id
            clean_name: 新的清洗后名称
            category: 语言分类（cn_pure/eng_pure/cn_eng_mixed 等）
        """
        inst = self.session.get(self.model, record_id)
        if inst:
            setattr(inst, "clean_name", clean_name)
            setattr(inst, "category", category)
            self._finalize(commit=True)

    def batch_update_clean_name_and_category(self, updates: list[dict[str, Any]]) -> int:
        """批量更新 clean_name 和 category，单事务提交."""
        rows = [
            {
                "id": int(row["id"]),
                "clean_name": str(row.get("clean_name") or ""),
                "category": str(row.get("category") or ""),
            }
            for row in updates
            if row.get("id")
        ]
        if not rows:
            return 0
        self.session.bulk_update_mappings(self.model, rows)
        self._finalize(commit=True)
        return len(rows)

    def batch_upsert_approvals(self, records: list[dict[str, Any]]) -> tuple[int, int]:
        """批量 upsert 伦理委员会审批记录，减少逐条 commit.

        按 (name, third_party_id, source) 定位记录；已存在且 is_manual=1
        的记录跳过，其余新增或更新。返回 (written, skipped)。
        """
        rows = [self._normalize_upsert_record(record) for record in records]
        rows = [row for row in rows if row is not None]
        if not rows:
            return 0, len(records)

        keys = [(row["name"], row["third_party_id"], row["source"]) for row in rows]
        existing_map: dict[tuple[str, str, str], TrialEthicCommitteeApproval] = {}
        for chunk in _chunked_ids(list(range(len(keys)))):
            chunk_keys = [keys[i] for i in chunk]
            stmt = select(self.model).where(
                self.model.name.in_([key[0] for key in chunk_keys]),
                self.model.third_party_id.in_([key[1] for key in chunk_keys]),
                self.model.source.in_([key[2] for key in chunk_keys]),
            )
            for inst in self.session.execute(stmt).scalars().all():
                key = (
                    str(getattr(inst, "name") or "").strip(),
                    str(getattr(inst, "third_party_id") or "").strip(),
                    str(getattr(inst, "source") or "").strip(),
                )
                existing_map[key] = inst

        written = 0
        skipped = len(records) - len(rows)
        for row in rows:
            key = (row["name"], row["third_party_id"], row["source"])
            existing = existing_map.get(key)
            if existing:
                if int(getattr(existing, "is_manual") or 0):
                    skipped += 1
                    continue
                self._apply_upsert_fields(existing, row)
            else:
                inst = self.model(**row)
                self.session.add(inst)
                existing_map[key] = inst
            written += 1

        self._finalize(commit=True)
        return written, skipped

    def upsert(
        self,
        name: str,
        third_party_id: str,
        source: str,
        clean_name: str | None = None,
        approval_date: str | None = None,
        review_conclusion: str | None = None,
        approval_number: str | None = None,
        contact_name: str | None = None,
        contact_phone: str | None = None,
        contact_email: str | None = None,
        contact_address: str | None = None,
        category: str | None = None,
        is_manual: int = 0,
    ) -> str:
        """按 (name, third_party_id, source) upsert 伦理委员会审批记录.

        如果记录已存在且 is_manual=1 则跳过（不覆盖手动维护的数据）。
        存在时仅更新传入的非 None 字段，不存在时新增一条完整记录。

        Args:
            name: 伦理委员会名称
            third_party_id: 第三方数据源 ID
            source: 来源（cde_trial/ctr_trial 等）
            clean_name: 清洗后名称
            approval_date: 批准日期
            review_conclusion: 审查结论
            approval_number: 批准文号
            contact_name: 联系人姓名
            contact_phone: 联系人电话
            contact_email: 联系人邮箱
            contact_address: 联系人地址
            category: 语言分类
            is_manual: 是否手动录入（0/1）

        Returns:
            "inserted" 表示新增，"updated" 表示更新，"skipped" 表示跳过
        """
        n = (name or "").strip()
        tpid = (third_party_id or "").strip()
        src = (source or "").strip()
        if not n or not src:
            return "skipped"

        existing = self.get_or_none(name=n, third_party_id=tpid, source=src)

        if existing:
            if int(getattr(existing, "is_manual") or 0):
                return "skipped"
            if clean_name is not None:
                setattr(existing, "clean_name", clean_name)
            if approval_date is not None:
                setattr(existing, "approval_date", approval_date)
            if review_conclusion is not None:
                setattr(existing, "review_conclusion", review_conclusion)
            if approval_number is not None:
                setattr(existing, "approval_number", approval_number)
            if contact_name is not None:
                setattr(existing, "contact_name", contact_name)
            if contact_phone is not None:
                setattr(existing, "contact_phone", contact_phone)
            if contact_email is not None:
                setattr(existing, "contact_email", contact_email)
            if contact_address is not None:
                setattr(existing, "contact_address", contact_address)
            if category is not None:
                setattr(existing, "category", category)
            setattr(existing, "is_manual", is_manual)
            self._finalize(commit=True)
            return "updated"
        else:
            self.session.add(
                self.model(
                    name=n,
                    clean_name=clean_name,
                    third_party_id=tpid,
                    approval_date=approval_date,
                    review_conclusion=review_conclusion,
                    approval_number=approval_number,
                    contact_name=contact_name,
                    contact_phone=contact_phone,
                    contact_email=contact_email,
                    contact_address=contact_address,
                    category=category,
                    source=src,
                    is_manual=is_manual,
                )
            )
            self._finalize(commit=True)
            return "inserted"

    @staticmethod
    def _normalize_upsert_record(record: dict[str, Any]) -> dict[str, Any] | None:
        """整理批量 upsert 输入，过滤无效记录。"""
        n = str(record.get("name") or "").strip()
        src = str(record.get("source") or "").strip()
        if not n or not src:
            return None
        return {
            "name": n,
            "clean_name": record.get("clean_name"),
            "third_party_id": str(record.get("third_party_id") or "").strip(),
            "approval_date": record.get("approval_date"),
            "review_conclusion": record.get("review_conclusion"),
            "approval_number": record.get("approval_number"),
            "contact_name": record.get("contact_name"),
            "contact_phone": record.get("contact_phone"),
            "contact_email": record.get("contact_email"),
            "contact_address": record.get("contact_address"),
            "category": record.get("category"),
            "source": src,
            "is_manual": int(record.get("is_manual") or 0),
        }

    @staticmethod
    def _apply_upsert_fields(instance: TrialEthicCommitteeApproval, record: dict[str, Any]) -> None:
        """将非 None 字段应用到已有记录。"""
        for field in (
            "clean_name",
            "approval_date",
            "review_conclusion",
            "approval_number",
            "contact_name",
            "contact_phone",
            "contact_email",
            "contact_address",
            "category",
        ):
            value = record.get(field)
            if value is not None:
                setattr(instance, field, value)
        setattr(instance, "is_manual", int(record.get("is_manual") or 0))
