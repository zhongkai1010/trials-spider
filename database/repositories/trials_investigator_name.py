"""trials_investigator_name -- Repository

研究者名称汇总表 CRUD,查询,统计与 upsert

迁移自 ``apps/investigator/database/trials_investigator_name.py``

"""

import threading
from typing import Any, Optional

from sqlalchemy import func, text, tuple_

from database.models import TrialInvestigatorName
from database.repositories.base import BaseRepository
from database.utils import retry_on_database_lock

_BATCH_UPSERT_LOCK = threading.RLock()


class TrialsInvestigatorNameRepository(BaseRepository[TrialInvestigatorName]):
    model = TrialInvestigatorName

    _IN_QUERY_CHUNK = 200

    def list_by_name(self, name: str, limit: int = 100) -> list[TrialInvestigatorName]:

        return self.list_by(name=name, limit=limit)

    def count_all_names(self) -> int:
        """统计记录总数."""
        return self.count_all()

    def count_by_category(self, *, category: str) -> int:
        """按 category 统计记录数（不区分 is_manual）。"""
        return self.session.query(self.model).filter(self.model.category == category).count()

    def count_candidates(self, *, category: str, is_manual: int = 0) -> int:
        """按 category 与 is_manual 统计候选记录数."""
        return self.session.query(self.model).filter(self.model.category == category, self.model.is_manual == is_manual).count()

    def count_auto_names(self, *, is_manual: int = 0) -> int:
        """统计自动记录数。"""
        return self.session.query(self.model).filter(self.model.is_manual == is_manual).count()

    def count_all_non_manual(self) -> int:
        """统计 is_manual=0 的记录总数."""
        return self.count_auto_names(is_manual=0)

    def get_all_id_bounds(self) -> tuple[int, int] | None:
        """获取全部记录的最小和最大 id。"""
        min_id, max_id = self.session.query(func.min(self.model.id), func.max(self.model.id)).one()
        if min_id is None or max_id is None:
            return None
        return int(min_id), int(max_id)

    def count_all_id_range(self, min_id: int, max_id: int) -> int:
        """统计指定 id 区间内的真实记录数。"""
        return (
            self.session.query(self.model)
            .filter(
                self.model.id >= min_id,
                self.model.id <= max_id,
            )
            .count()
        )

    def get_non_manual_id_bounds(self) -> tuple[int, int] | None:
        """获取非人工记录的最小和最大 id。"""
        min_id, max_id = (
            self.session.query(func.min(self.model.id), func.max(self.model.id))
            .filter(self.model.is_manual == 0)
            .one()
        )
        if min_id is None or max_id is None:
            return None
        return int(min_id), int(max_id)

    def get_candidate_id_bounds(self, *, category: str, is_manual: int | None = None) -> tuple[int, int] | None:
        """获取指定 category 记录的最小和最大 id。"""
        query = self.session.query(func.min(self.model.id), func.max(self.model.id)).filter(self.model.category == category)
        if is_manual is not None:
            query = query.filter(self.model.is_manual == is_manual)
        min_id, max_id = query.one()
        if min_id is None or max_id is None:
            return None
        return int(min_id), int(max_id)

    def fetch_entities_id_window(
        self,
        *,
        min_id: int,
        max_id: int,
        after_id: int,
        limit: int,
    ) -> list[TrialInvestigatorName]:
        """按 id keyset 窗口读取 ORM 记录。"""
        return (
            self.session.query(self.model)
            .filter(self.model.id >= min_id, self.model.id <= max_id, self.model.id > after_id)
            .order_by(self.model.id)
            .limit(limit)
            .all()
        )

    def fetch_non_manual_entities_id_window(
        self,
        *,
        min_id: int,
        max_id: int,
        after_id: int,
        limit: int,
    ) -> list[TrialInvestigatorName]:
        """Fetch non-manual ORM rows by id keyset window."""
        return (
            self.session.query(self.model)
            .filter(
                self.model.is_manual == 0,
                self.model.id >= min_id,
                self.model.id <= max_id,
                self.model.id > after_id,
            )
            .order_by(self.model.id)
            .limit(limit)
            .all()
        )

    def fetch_candidate_entities_id_window(
        self,
        *,
        min_id: int,
        max_id: int,
        after_id: int,
        limit: int,
        category: str,
        is_manual: int | None = None,
    ) -> list[TrialInvestigatorName]:
        """Fetch category ORM rows by id keyset window."""
        query = self.session.query(self.model).filter(
            self.model.category == category,
            self.model.id >= min_id,
            self.model.id <= max_id,
            self.model.id > after_id,
        )
        if is_manual is not None:
            query = query.filter(self.model.is_manual == is_manual)
        return query.order_by(self.model.id).limit(limit).all()

    def fetch_all_non_manual_range(
        self,
        offset: int,
        limit: int,
    ) -> list[dict[str, Any]]:
        """分页查询 is_manual=0 的记录."""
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

    def update_clean_name_and_category(
        self,
        record_id: int,
        new_clean_name: str,
        new_category: str,
        *,
        commit: bool = True,
    ) -> None:
        """更新 clean_name 与 category（仅 is_manual=0）."""
        row = self.session.query(self.model).filter(self.model.id == record_id).first()
        if not row or int(getattr(row, "is_manual") or 0):
            return
        setattr(row, "clean_name", new_clean_name)
        setattr(row, "category", new_category)
        if commit:
            self._finalize(commit=True)

    def ensure_cn_match_indexes(self) -> None:
        """确保中文研究者匹配依赖的组合索引存在。"""
        self.session.execute(
            text(
                "CREATE INDEX IF NOT EXISTS "
                "idx_trials_investigator_name_manual_clean_inst "
                "ON trials_investigator_name(is_manual, clean_name, institution_clean_name)",
            ),
        )
        # 标准表二元键索引，加速 EXISTS 子查询
        self.session.execute(
            text(
                "CREATE INDEX IF NOT EXISTS "
                "idx_trials_investigator_clean_inst "
                "ON trials_investigator(clean_name, institution_clean_name)",
            ),
        )
        self._finalize(commit=True)

    def count_cn_match_eligible(self, *, is_manual: int = 0) -> int:
        """统计二元键非空的候选记录数（clean_name + institution_clean_name）。"""
        return (
            self.session.query(self.model)
            .filter(
                self.model.is_manual == is_manual,
                func.trim(func.coalesce(self.model.clean_name, "")) != "",
                func.trim(func.coalesce(self.model.institution_clean_name, "")) != "",
            )
            .count()
        )

    def count_cn_match_matched_groups(self, *, is_manual: int = 0) -> int:
        """统计会与 trials_investigator 二元键命中的候选分组数。"""
        row = self.session.execute(
            text(
                """
                SELECT COUNT(*) FROM (
                    SELECT 1
                    FROM trials_investigator_name n
                    WHERE n.is_manual = :is_manual
                      AND trim(coalesce(n.clean_name, '')) != ''
                      AND trim(coalesce(n.institution_clean_name, '')) != ''
                      AND EXISTS (
                        SELECT 1
                        FROM trials_investigator s
                        WHERE s.clean_name = n.clean_name
                          AND s.institution_clean_name = n.institution_clean_name
                          AND trim(coalesce(s.clean_name, '')) != ''
                          AND trim(coalesce(s.institution_clean_name, '')) != ''
                      )
                    GROUP BY n.clean_name, n.institution_clean_name
                )
                """,
            ),
            {"is_manual": is_manual},
        ).scalar()
        return int(row or 0)

    def bulk_mark_is_manual_matched_by_standard(self, *, is_manual: int = 1) -> int:
        """一次性将 name 表与 trials_investigator 二元键匹配的记录标为 is_manual。"""
        updated_rows: list[int] = []

        def _do() -> None:
            result = self.session.execute(
                text(
                    """
                    UPDATE trials_investigator_name
                    SET is_manual = :is_manual
                    WHERE is_manual = 0
                      AND trim(coalesce(clean_name, '')) != ''
                      AND trim(coalesce(institution_clean_name, '')) != ''
                      AND EXISTS (
                        SELECT 1
                        FROM trials_investigator s
                        WHERE s.clean_name = trials_investigator_name.clean_name
                          AND s.institution_clean_name = trials_investigator_name.institution_clean_name
                          AND trim(coalesce(s.clean_name, '')) != ''
                          AND trim(coalesce(s.institution_clean_name, '')) != ''
                      )
                    """,
                ),
                {"is_manual": is_manual},
            )
            updated = int(result.rowcount or 0)
            updated_rows.append(updated)
            if updated:
                self._finalize(commit=True)

        retry_on_database_lock(
            _do,
            desc="trials_investigator_name.bulk_mark_is_manual_matched_by_standard",
        )
        return updated_rows[0] if updated_rows else 0

    def fetch_cn_match_key_groups(self, *, is_manual: int = 0) -> list[dict[str, Any]]:
        """按 clean_name + institution_clean_name 分组读取候选键。"""
        from sqlalchemy import func

        rows = (
            self.session.query(
                self.model.clean_name,
                self.model.institution_clean_name,
                func.count(self.model.id).label("count"),
            )
            .filter(
                self.model.is_manual == is_manual,
                func.trim(func.coalesce(self.model.clean_name, "")) != "",
                func.trim(func.coalesce(self.model.institution_clean_name, "")) != "",
            )
            .group_by(self.model.clean_name, self.model.institution_clean_name)
            .order_by(self.model.clean_name, self.model.institution_clean_name)
            .all()
        )
        return [
            {
                "clean_name": str(r[0] or "").strip(),
                "institution_clean_name": str(r[1] or "").strip(),
                "count": int(r[2] or 0),
            }
            for r in rows
            if r[0] and r[1]
        ]

    def fetch_candidates_range(
        self,
        offset: int,
        limit: int,
        *,
        category: str,
        is_manual: int = 0,
    ) -> list[dict[str, Any]]:
        """按条件分页查询候选记录."""
        rows = self.session.query(self.model).filter(self.model.category == category, self.model.is_manual == is_manual).order_by(self.model.id).offset(offset).limit(limit).all()
        return [{c.key: getattr(r, c.key) for c in self.model.__table__.columns} for r in rows]

    def upsert(
        self,
        *,
        name: str,
        source: str,
        third_party_id: str,
        institution_name: Optional[str] = None,
        clean_name: Optional[str] = None,
        institution_clean_name: Optional[str] = None,
        degree: Optional[str] = None,
        title: Optional[str] = None,
        phone: Optional[str] = None,
        email: Optional[str] = None,
        specialty_name: Optional[str] = None,
        category: Optional[str] = None,
        country: Optional[str] = None,
        province: Optional[str] = None,
        city: Optional[str] = None,
        district: Optional[str] = None,
        address: Optional[str] = None,
        is_manual: int = 0,
        commit: bool = True,
    ) -> str:
        """按 (name, institution_name, source, third_party_id) upsert.

        Returns:
            inserted | updated | skipped
        """
        n = (name or "").strip()
        src = (source or "").strip()
        third_id = (third_party_id or "").strip()
        ins = (institution_name or "").strip()
        if not n or not src or not third_id:
            return "skipped"

        existing = self.get_or_none(name=n, institution_name=ins, source=src, third_party_id=third_id)

        if existing:
            if int(getattr(existing, "is_manual") or 0):
                return "skipped"

            for k, v in [
                ("clean_name", clean_name),
                ("institution_clean_name", institution_clean_name),
                ("degree", degree),
                ("title", title),
                ("phone", phone),
                ("email", email),
                ("specialty_name", specialty_name),
                ("category", category),
                ("country", country),
                ("province", province),
                ("city", city),
                ("district", district),
                ("address", address),
            ]:
                if v is not None:
                    setattr(existing, k, v)
            setattr(existing, "is_manual", 1 if int(is_manual) == 1 else 0)

            self._finalize(commit=commit)

            return "updated"
        else:
            self.session.add(
                self.model(
                    name=n,
                    clean_name=clean_name,
                    institution_name=ins,
                    institution_clean_name=institution_clean_name,
                    degree=degree,
                    title=title,
                    phone=phone,
                    email=email,
                    specialty_name=specialty_name,
                    category=category,
                    source=src,
                    third_party_id=third_id,
                    country=country,
                    province=province,
                    city=city,
                    district=district,
                    address=address,
                    is_manual=1 if int(is_manual) == 1 else 0,
                )
            )

            self._finalize(commit=commit)

            return "inserted"

    @staticmethod
    def _normalize_upsert_record(record: dict[str, Any]) -> dict[str, Any] | None:
        """Normalize one upsert dict and return None when required keys are missing."""
        name = str(record.get("name") or "").strip()
        source = str(record.get("source") or "").strip()
        third_party_id = str(record.get("third_party_id") or "").strip()
        institution_name = str(record.get("institution_name") or "").strip()
        if not name or not source or not third_party_id:
            return None

        item = dict(record)
        item["name"] = name
        item["source"] = source
        item["third_party_id"] = third_party_id
        item["institution_name"] = institution_name
        item["is_manual"] = 1 if int(item.get("is_manual") or 0) == 1 else 0
        return item

    @classmethod
    def _dedupe_upsert_records(cls, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Dedupe by target unique key, keeping the last record in the batch."""
        by_key: dict[tuple[str, str, str, str], dict[str, Any]] = {}
        for record in records or []:
            item = cls._normalize_upsert_record(record)
            if item is None:
                continue
            key = (
                str(item.get("name") or ""),
                str(item.get("institution_name") or ""),
                str(item.get("source") or ""),
                str(item.get("third_party_id") or ""),
            )
            by_key[key] = item
        return list(by_key.values())

    def _fetch_existing_by_keys(
        self,
        keys: list[tuple[str, str, str, str]],
    ) -> dict[tuple[str, str, str, str], TrialInvestigatorName]:
        """Fetch existing rows for target unique keys in chunks."""
        existing: dict[tuple[str, str, str, str], TrialInvestigatorName] = {}
        if not keys:
            return existing

        key_expr = tuple_(
            self.model.name,
            self.model.institution_name,
            self.model.source,
            self.model.third_party_id,
        )
        for start in range(0, len(keys), self._IN_QUERY_CHUNK):
            chunk = keys[start : start + self._IN_QUERY_CHUNK]
            rows = self.session.query(self.model).filter(key_expr.in_(chunk)).all()
            for row in rows:
                key = (
                    str(getattr(row, "name") or ""),
                    str(getattr(row, "institution_name") or ""),
                    str(getattr(row, "source") or ""),
                    str(getattr(row, "third_party_id") or ""),
                )
                existing[key] = row
        return existing

    @staticmethod
    def _apply_upsert_fields(row: TrialInvestigatorName, record: dict[str, Any]) -> bool:
        """Apply non-null upsert fields to an existing row; return whether anything changed."""
        changed = False
        for key in (
            "clean_name",
            "institution_clean_name",
            "degree",
            "title",
            "phone",
            "email",
            "specialty_name",
            "category",
            "country",
            "province",
            "city",
            "district",
            "address",
        ):
            value = record.get(key)
            if value is not None and getattr(row, key) != value:
                setattr(row, key, value)
                changed = True

        is_manual = 1 if int(record.get("is_manual") or 0) == 1 else 0
        if int(getattr(row, "is_manual") or 0) != is_manual:
            setattr(row, "is_manual", is_manual)
            changed = True
        return changed

    def batch_upsert(self, records: list[dict[str, Any]]) -> dict[str, int]:
        """批量 upsert 研究者名称记录，每批只查询一次已有唯一键。"""
        with _BATCH_UPSERT_LOCK:
            return self._batch_upsert_locked(records)

    def _batch_upsert_locked(self, records: list[dict[str, Any]]) -> dict[str, int]:
        """持有进程内写锁执行批量 upsert。"""
        stats = {"inserted": 0, "updated": 0, "skipped": 0}
        deduped = self._dedupe_upsert_records(records)
        if not deduped:
            stats["skipped"] = len(records or [])
            return stats

        keys = [
            (
                str(record.get("name") or ""),
                str(record.get("institution_name") or ""),
                str(record.get("source") or ""),
                str(record.get("third_party_id") or ""),
            )
            for record in deduped
        ]
        existing_by_key = self._fetch_existing_by_keys(keys)

        skipped_invalid_or_duplicate = max(len(records or []) - len(deduped), 0)
        stats["skipped"] += skipped_invalid_or_duplicate

        for record, key in zip(deduped, keys):
            existing = existing_by_key.get(key)
            if existing is not None:
                if int(getattr(existing, "is_manual") or 0):
                    stats["skipped"] += 1
                    continue
                if self._apply_upsert_fields(existing, record):
                    stats["updated"] += 1
                else:
                    stats["skipped"] += 1
                continue

            self.session.add(
                self.model(
                    name=str(record.get("name") or ""),
                    clean_name=record.get("clean_name"),
                    institution_name=str(record.get("institution_name") or ""),
                    institution_clean_name=record.get("institution_clean_name"),
                    degree=record.get("degree"),
                    title=record.get("title"),
                    phone=record.get("phone"),
                    email=record.get("email"),
                    specialty_name=record.get("specialty_name"),
                    category=record.get("category"),
                    source=str(record.get("source") or ""),
                    third_party_id=str(record.get("third_party_id") or ""),
                    country=record.get("country"),
                    province=record.get("province"),
                    city=record.get("city"),
                    district=record.get("district"),
                    address=record.get("address"),
                    is_manual=1 if int(record.get("is_manual") or 0) == 1 else 0,
                )
            )
            stats["inserted"] += 1

        self._finalize(commit=True)
        return stats

    def fetch_range(self, *, offset: int, limit: int) -> list[dict[str, Any]]:

        rows = self.session.query(self.model).order_by(self.model.id).offset(offset).limit(limit).all()
        return [
            {
                "id": r.id,
                "institution_name": r.institution_name,
                "institution_clean_name": r.institution_clean_name,
                "country": r.country,
                "province": r.province,
                "city": r.city,
                "district": r.district,
                "address": r.address,
                "is_manual": r.is_manual,
            }
            for r in rows
        ]

    def fetch_for_classify_range(self, *, offset: int, limit: int) -> list[dict[str, Any]]:

        rows = self.session.query(self.model).order_by(self.model.id).offset(offset).limit(limit).all()
        return [{"id": r.id, "clean_name": r.clean_name, "category": r.category, "is_manual": r.is_manual} for r in rows]

    def fetch_for_cn_match_range(self, *, offset: int, limit: int) -> list[dict[str, Any]]:

        rows = self.session.query(self.model).order_by(self.model.id).offset(offset).limit(limit).all()
        return [
            {
                "id": r.id,
                "clean_name": r.clean_name,
                "institution_clean_name": r.institution_clean_name,
                "is_manual": r.is_manual,
            }
            for r in rows
        ]

    def fetch_all_by_category(self, *, category: str) -> list[dict[str, Any]]:

        rows = self.session.query(self.model).filter(self.model.category == category).order_by(self.model.id).all()
        return [{c.key: getattr(r, c.key) for c in self.model.__table__.columns} for r in rows]

    def update_institution_by_id(
        self,
        *,
        row_id: int,
        institution_clean_name: Optional[str] = None,
        country: Optional[str] = None,
        province: Optional[str] = None,
        city: Optional[str] = None,
        district: Optional[str] = None,
        address: Optional[str] = None,
        commit: bool = True,
    ) -> bool:
        """按主键更新机构与区划字段(仅 is_manual=0)."""
        inst = self.session.get(self.model, row_id)
        if not inst:
            return False
        if int(getattr(inst, "is_manual") or 0):
            return False
        if institution_clean_name is not None:
            setattr(inst, "institution_clean_name", institution_clean_name)
        if country is not None:
            setattr(inst, "country", country)
        if province is not None:
            setattr(inst, "province", province)
        if city is not None:
            setattr(inst, "city", city)
        if district is not None:
            setattr(inst, "district", district)
        if address is not None:
            setattr(inst, "address", address)
        if commit:
            self._finalize(commit=True)
        return True

    def update_category_by_id(self, *, row_id: int, category: Optional[str], commit: bool = True) -> bool:

        inst = self.session.get(self.model, row_id)
        if not inst:
            return False
        if category is not None:
            setattr(inst, "category", category)
        if commit:
            self._finalize(commit=True)
        return True

    def update_is_manual_by_id(self, *, row_id: int, is_manual: int, commit: bool = True) -> bool:

        inst = self.session.get(self.model, row_id)
        if not inst:
            return False
        setattr(inst, "is_manual", is_manual)
        if commit:
            self._finalize(commit=True)
        return True

    def bulk_update_is_manual_by_match_key(
        self,
        *,
        clean_name: str,
        institution_clean_name: str,
        is_manual: int = 1,
    ) -> int:
        """按研究者标准匹配二元键批量标记 is_manual。"""
        clean = (clean_name or "").strip()
        inst = (institution_clean_name or "").strip()
        if not clean or not inst:
            return 0
        updated = (
            self.session.query(self.model)
            .filter(
                self.model.clean_name == clean,
                self.model.institution_clean_name == inst,
                self.model.is_manual == 0,
            )
            .update({"is_manual": is_manual}, synchronize_session=False)
        )
        if updated:
            self._finalize(commit=True)
        return int(updated or 0)

    def update_clean_name_by_id(self, *, row_id: int, clean_name: Optional[str], commit: bool = True) -> bool:

        inst = self.session.get(self.model, row_id)
        if not inst:
            return False
        if clean_name is not None:
            setattr(inst, "clean_name", clean_name)
        if commit:
            self._finalize(commit=True)
        return True

    def delete_by_id(self, *, row_id: int, commit: bool = True) -> bool:

        inst = self.session.get(self.model, row_id)
        if not inst:
            return False
        self.session.delete(inst)
        if commit:
            self._finalize(commit=True)
        return True

    def update_clean_name_by_category(self, *, category: str, clean_name: Optional[str]) -> int:

        if clean_name is None:
            return 0
        count = self.session.query(self.model).filter(self.model.category == category).update({"clean_name": clean_name})
        self._finalize(commit=True)
        return count
