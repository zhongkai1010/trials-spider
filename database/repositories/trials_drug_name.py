"""trials_drug_name -- Repository

药品名称汇总表按 (name, third_party_id, source, company_name) upsert
"""

from __future__ import annotations

import threading
from typing import Any

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from database.models import TrialDrugName
from database.repositories.base import BaseRepository
from database.utils import retry_on_database_lock

# 多线程 worker 共写同一 SQLite 文件时串行化 commit，减轻 database is locked / 并发 INSERT 竞态
_BATCH_COMMIT_LOCK = threading.RLock()


class TrialsDrugNameRepository(BaseRepository[TrialDrugName]):
    """药品名称汇总表 Repository."""

    model = TrialDrugName

    @staticmethod
    def _normalize_company_name(company_name: str | None) -> str:
        """统一 company_name 参与唯一键比对时的空值口径."""
        return (company_name or "").strip()

    def get_or_none_by_key(
        self,
        name: str,
        third_party_id: str,
        source: str,
        company_name: str | None = None,
    ) -> TrialDrugName | None:
        """按业务唯一键查询记录.

        Args:
            name: 药品名称
            third_party_id: 第三方数据源 ID
            source: 来源标识
            company_name: 企业名称

        Returns:
            匹配的模型实例，或 None
        """
        n = (name or "").strip()
        tpid = (third_party_id or "").strip()
        src = (source or "").strip()
        cn = self._normalize_company_name(company_name)
        if not n or not src:
            return None
        return (
            self.session.query(self.model)
            .filter(
                self.model.name == n,
                self.model.third_party_id == tpid,
                self.model.source == src,
                func.coalesce(self.model.company_name, "") == cn,
            )
            .first()
        )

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
        return self.session.query(self.model).filter(self.model.category == category, self.model.is_manual == is_manual).count()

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
        return self.session.query(self.model).filter(self.model.is_manual == 0).order_by(self.model.id).offset(offset).limit(limit).all()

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
        return self.session.query(self.model).filter(self.model.category == category, self.model.is_manual == is_manual).order_by(self.model.id).offset(offset).limit(limit).all()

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
            字典列表，每条包含 id、name、clean_name 和 category 字段
        """
        rows = self.session.query(self.model).filter(self.model.is_manual == 0).order_by(self.model.id).offset(offset).limit(limit).all()
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
                "category": str(getattr(r, "category") or ""),
            }
            for r in rows
        ]

    def fetch_all_candidates(self) -> list[dict[str, Any]]:
        """查询所有已清洗的候选记录（is_manual=0 且 clean_name 非空）.

        用于 8_group_merge 分组聚合。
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

    @staticmethod
    def _resolve_company_clean_name(rec: dict[str, Any], company_name: str | None) -> str | None:
        """解析企业清洗名；未显式传入时与 ``company_name`` 保持一致。"""
        raw = rec.get("company_clean_name")
        if raw is not None:
            text = str(raw).strip()
            return text or None
        return company_name

    def _apply_auto_fields(
        self,
        row: TrialDrugName,
        rec: dict[str, Any],
        *,
        is_manual: int,
    ) -> None:
        """将爬虫写入字段应用到已有行（``is_manual=0`` 时由 upsert 调用）。"""
        n = (rec.get("name") or "").strip()
        cn = self._normalize_company_name(rec.get("company_name")) or None
        ccn = self._resolve_company_clean_name(rec, cn)
        setattr(row, "name", n)
        setattr(row, "clean_name", n)
        for field in (
            "category",
            "drug_type",
            "dosage_form",
            "specification",
            "registration_class",
            "event_date",
            "event_summary",
        ):
            value = rec.get(field)
            if value is not None:
                setattr(row, field, value)
        setattr(row, "company_name", cn)
        setattr(row, "company_clean_name", ccn)
        setattr(row, "is_manual", is_manual)

    @staticmethod
    def _dedupe_records_by_key(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """按 (name, third_party_id, source, company_name) 去重，保留首次出现顺序。"""
        by_key: dict[tuple[str, str, str, str], dict[str, Any]] = {}
        for rec in records:
            name = (rec.get("name") or "").strip()
            tpid = (rec.get("third_party_id") or "").strip()
            src = (rec.get("source") or "").strip()
            cn = TrialsDrugNameRepository._normalize_company_name(rec.get("company_name"))
            if not name or not src:
                continue
            key = (name, tpid, src, cn)
            if key not in by_key:
                by_key[key] = rec
        return list(by_key.values())

    def _upsert_record_in_session(
        self,
        rec: dict[str, Any],
        *,
        is_manual: int,
    ) -> str:
        """在当前 session 内 upsert 单条（不 commit）。返回结果状态。"""
        n = (rec.get("name") or "").strip()
        tpid = (rec.get("third_party_id") or "").strip()
        src = (rec.get("source") or "").strip()
        cn = self._normalize_company_name(rec.get("company_name"))
        if not n or not src:
            return "skipped"

        existing = self.get_or_none_by_key(n, tpid, src, company_name=cn)
        if existing:
            if int(getattr(existing, "is_manual") or 0):
                return "skipped"
            self._apply_auto_fields(existing, rec, is_manual=is_manual)
            return "updated"

        normalized_company_name = cn or None
        normalized_company_clean_name = self._resolve_company_clean_name(rec, normalized_company_name)
        self.session.add(
            self.model(
                name=n,
                clean_name=n,
                third_party_id=tpid,
                source=src,
                category=rec.get("category"),
                drug_type=rec.get("drug_type"),
                dosage_form=rec.get("dosage_form"),
                specification=rec.get("specification"),
                registration_class=rec.get("registration_class"),
                company_name=normalized_company_name,
                company_clean_name=normalized_company_clean_name,
                event_date=rec.get("event_date"),
                event_summary=rec.get("event_summary"),
                is_manual=is_manual,
            )
        )
        return "inserted"

    def _commit_with_retry(
        self,
        desc: str,
        *,
        max_retries: int = 5,
        retry_delay: float = 0.3,
    ) -> None:
        """带锁与 database locked 重试的 commit。"""

        def _do_commit() -> None:
            self._finalize(commit=True)

        with _BATCH_COMMIT_LOCK:
            retry_on_database_lock(
                _do_commit,
                desc=desc,
                max_retries=max_retries,
                retry_delay=retry_delay,
            )

    def upsert(  # pyrefly: ignore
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
        max_retries: int = 5,
        retry_delay: float = 0.3,
    ) -> str:
        """按 (name, third_party_id, source, company_name) upsert 药品名称.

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
            max_retries: database locked 时最大重试次数
            retry_delay: 重试间隔（秒）

        Returns:
            "inserted" 表示新增，"updated" 表示更新，"skipped" 表示跳过
        """
        rec = {
            "name": (name or "").strip(),
            "third_party_id": (third_party_id or "").strip(),
            "source": (source or "").strip(),
            "category": category,
            "drug_type": drug_type,
            "dosage_form": dosage_form,
            "specification": specification,
            "registration_class": registration_class,
            "company_name": company_name,
            "event_date": event_date,
            "event_summary": event_summary,
        }
        if not rec["name"] or not rec["source"]:
            return "skipped"

        result: str = "skipped"

        def _write() -> None:
            nonlocal result
            result = self._upsert_record_in_session(rec, is_manual=is_manual)
            if result == "skipped":
                return
            self._commit_with_retry(
                "trials_drug_name.upsert",
                max_retries=max_retries,
                retry_delay=retry_delay,
            )

        try:
            with _BATCH_COMMIT_LOCK:
                retry_on_database_lock(
                    _write,
                    desc="trials_drug_name.upsert",
                    max_retries=max_retries,
                    retry_delay=retry_delay,
                )
        except IntegrityError:
            self.session.rollback()
            with _BATCH_COMMIT_LOCK:
                retry_on_database_lock(
                    _write,
                    desc="trials_drug_name.upsert-retry",
                    max_retries=max_retries,
                    retry_delay=retry_delay,
                )
        return result

    def batch_upsert(  # pyrefly: ignore
        self,
        records: list[dict[str, Any]],
        *,
        is_manual: int = 0,
        max_retries: int = 5,
        retry_delay: float = 0.3,
    ) -> int:
        """批量 upsert 药品名称，所有记录在单个事务中提交.

        按 (name, third_party_id, source, company_name) 去重后逐条判断：
        - 存在且 is_manual=1 则跳过
        - 存在且 is_manual=0 则更新可变字段
        - 不存在则新增
        commit 使用进程内写锁 + database locked 重试；遇唯一约束冲突时 rollback 后逐条重试。

        Args:
            records: 记录字典列表
            is_manual: 是否手动录入
            max_retries: database locked 时最大重试次数
            retry_delay: 重试间隔（秒）

        Returns:
            成功 upsert 的记录数
        """
        if not records:
            return 0

        deduped = self._dedupe_records_by_key(records)
        if not deduped:
            return 0

        return self._batch_upsert_try_commit(
            deduped,
            is_manual=is_manual,
            max_retries=max_retries,
            retry_delay=retry_delay,
        )

    def _batch_upsert_try_commit(
        self,
        deduped: list[dict[str, Any]],
        *,
        is_manual: int,
        max_retries: int,
        retry_delay: float,
    ) -> int:
        """尝试批量写入；失败时 rollback 后逐条写入。"""

        def _batch_write() -> int:
            n_ok = 0
            for rec in deduped:
                if self._upsert_record_in_session(rec, is_manual=is_manual) != "skipped":
                    n_ok += 1
            self._commit_with_retry(
                "trials_drug_name.batch_upsert",
                max_retries=max_retries,
                retry_delay=retry_delay,
            )
            return n_ok

        written: list[int] = [0]

        def _batch_with_count() -> None:
            written[0] = _batch_write()

        try:
            with _BATCH_COMMIT_LOCK:
                retry_on_database_lock(
                    _batch_with_count,
                    desc="trials_drug_name.batch_upsert",
                    max_retries=max_retries,
                    retry_delay=retry_delay,
                )
            return written[0]
        except IntegrityError:
            self.session.rollback()
            with _BATCH_COMMIT_LOCK:
                return self._batch_upsert_one_by_one(
                    deduped,
                    is_manual=is_manual,
                    max_retries=max_retries,
                    retry_delay=retry_delay,
                )

    def _batch_upsert_one_by_one(
        self,
        deduped: list[dict[str, Any]],
        *,
        is_manual: int,
        max_retries: int,
        retry_delay: float,
    ) -> int:
        """逐条 upsert 并各自 commit（用于批量提交唯一约束冲突后的回退）。"""
        count = 0
        for rec in deduped:

            def _one() -> None:
                if self._upsert_record_in_session(rec, is_manual=is_manual) == "skipped":
                    return
                self._commit_with_retry(
                    "trials_drug_name.batch_upsert-fallback",
                    max_retries=max_retries,
                    retry_delay=retry_delay,
                )

            with _BATCH_COMMIT_LOCK:
                retry_on_database_lock(
                    _one,
                    desc="trials_drug_name.batch_upsert-fallback",
                    max_retries=max_retries,
                    retry_delay=retry_delay,
                )
            if (rec.get("name") or "").strip() and (rec.get("source") or "").strip():
                count += 1
        return count
