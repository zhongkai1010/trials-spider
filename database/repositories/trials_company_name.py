"""trials_company_name -- Repository

企业名称汇总表按 (third_party_id, source) 判断存在；``is_manual=0`` 时更新名称与事件字段，否则插入。
"""

from __future__ import annotations

import threading
from typing import Any

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from database.models import TrialCompanyName
from database.repositories.base import BaseRepository
from database.utils import retry_on_database_lock

# 多线程 worker 共写同一 SQLite 文件时串行化 commit，减轻 database is locked / 并发 INSERT 竞态
_BATCH_COMMIT_LOCK = threading.RLock()


class TrialsCompanyNameRepository(BaseRepository[TrialCompanyName]):
    """企业名称汇总表 Repository."""

    model = TrialCompanyName

    def get_or_none_by_source_key(
        self,
        third_party_id: str,
        source: str,
    ) -> TrialCompanyName | None:
        """按 (third_party_id, source) 查询记录.

        Args:
            third_party_id: 第三方数据源 ID
            source: 来源标识

        Returns:
            匹配的模型实例，或 None
        """
        tpid = (third_party_id or "").strip()
        src = (source or "").strip()
        if not tpid or not src:
            return None
        return self.get_or_none(third_party_id=tpid, source=src)

    def get_or_none_by_key(
        self,
        name: str,
        third_party_id: str,
        source: str,
    ) -> TrialCompanyName | None:
        """按 (name, third_party_id, source) 查询记录（历史兼容，写入请用 ``get_or_none_by_source_key``）.

        Args:
            name: 企业名称
            third_party_id: 第三方数据源 ID
            source: 来源标识

        Returns:
            匹配的模型实例，或 None
        """
        return self.get_or_none(name=name, third_party_id=third_party_id, source=source)

    def count_all_non_manual(self) -> int:
        """统计 is_manual=0 的记录总数.

        查询 trials_company_name 表中 is_manual == 0 的记录数。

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

    def fetch_all_non_manual_range(
        self,
        offset: int,
        limit: int,
    ) -> list[dict[str, Any]]:
        """分页查询 is_manual=0 的记录.

        按 id 升序分页查询 is_manual=0 的记录。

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

    def fetch_non_manual_entities_range(
        self,
        offset: int,
        limit: int,
    ) -> list[TrialCompanyName]:
        """分页查询 is_manual=0 的 ORM 实体（内存中修改后批量提交，避免逐条再查）.

        Args:
            offset: 偏移量（从 0 开始）
            limit: 每页条数

        Returns:
            ``TrialCompanyName`` 实体列表，按 id 升序
        """
        return self.session.query(self.model).filter(self.model.is_manual == 0).order_by(self.model.id).offset(offset).limit(limit).all()

    def get_non_manual_id_bounds(self) -> tuple[int, int] | None:
        """获取 is_manual=0 记录的 id 边界.

        Returns:
            ``(min_id, max_id)``；无记录时返回 None。
        """
        row = (
            self.session.query(func.min(self.model.id), func.max(self.model.id))
            .filter(self.model.is_manual == 0)
            .one()
        )
        min_id, max_id = row
        if min_id is None or max_id is None:
            return None
        return int(min_id), int(max_id)

    def get_candidate_id_bounds(self, *, category: str, is_manual: int = 0) -> tuple[int, int] | None:
        """获取指定 category 候选记录的 id 边界.

        Args:
            category: 语言分类。
            is_manual: 是否手动录入。

        Returns:
            ``(min_id, max_id)``；无记录时返回 None。
        """
        row = (
            self.session.query(func.min(self.model.id), func.max(self.model.id))
            .filter(self.model.category == category, self.model.is_manual == is_manual)
            .one()
        )
        min_id, max_id = row
        if min_id is None or max_id is None:
            return None
        return int(min_id), int(max_id)

    def fetch_non_manual_entities_id_window(
        self,
        *,
        min_id: int,
        max_id: int,
        after_id: int,
        limit: int,
    ) -> list[TrialCompanyName]:
        """按 id 窗口 keyset 查询 is_manual=0 的 ORM 实体.

        Args:
            min_id: 当前线程负责的最小 id。
            max_id: 当前线程负责的最大 id。
            after_id: 上一批最后 id；第一批可传 ``min_id - 1``。
            limit: 每批条数。

        Returns:
            ``TrialCompanyName`` 实体列表，按 id 升序。
        """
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

    def fetch_candidate_entities_range(
        self,
        offset: int,
        limit: int,
        *,
        category: str,
        is_manual: int = 0,
    ) -> list[TrialCompanyName]:
        """按 category 分页查询 ORM 实体（内存中修改后批量提交，避免逐条再查）.

        Args:
            offset: 偏移量（从 0 开始）
            limit: 每页条数
            category: 语言分类
            is_manual: 是否手动录入（0/1），默认 0

        Returns:
            ``TrialCompanyName`` 实体列表，按 id 升序
        """
        return self.session.query(self.model).filter(self.model.category == category, self.model.is_manual == is_manual).order_by(self.model.id).offset(offset).limit(limit).all()

    def fetch_candidate_entities_id_window(
        self,
        *,
        min_id: int,
        max_id: int,
        after_id: int,
        limit: int,
        category: str,
        is_manual: int = 0,
    ) -> list[TrialCompanyName]:
        """按 id 窗口 keyset 查询指定 category 的 ORM 实体.

        使用 ``id > after_id`` 避免 OFFSET 后半段扫描，并避免处理过程中修改
        category 导致 OFFSET 跳页。
        """
        return (
            self.session.query(self.model)
            .filter(
                self.model.category == category,
                self.model.is_manual == is_manual,
                self.model.id >= min_id,
                self.model.id <= max_id,
                self.model.id > after_id,
            )
            .order_by(self.model.id)
            .limit(limit)
            .all()
        )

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

    def update_clean_name_and_category(
        self,
        record_id: int,
        new_clean_name: str,
        new_category: str,
        *,
        commit: bool = True,
    ) -> None:
        """更新 clean_name 和 category.

        Args:
            record_id: 记录主键 id
            new_clean_name: 新的清洗后名称
            new_category: 新的语言分类
            commit: 是否立即提交；批量处理时传 False，由调用方统一 commit
        """
        row = self.session.get(self.model, record_id)
        if row:
            setattr(row, "clean_name", new_clean_name)
            setattr(row, "category", new_category)
            if commit:
                self._finalize(commit=True)

    def update_clean_name(
        self,
        record_id: int,
        new_clean_name: str,
        *,
        commit: bool = True,
    ) -> None:
        """更新 clean_name.

        Args:
            record_id: 记录主键 id
            new_clean_name: 新的清洗后名称
            commit: 是否立即提交；批量处理时传 False，由调用方统一 commit
        """
        row = self.session.get(self.model, record_id)
        if row:
            setattr(row, "clean_name", new_clean_name)
            if commit:
                self._finalize(commit=True)

    def update_match_result(
        self,
        record_id: int,
        *,
        new_clean_name: str,
        category: str | None = None,
        country: str | None = None,
        province: str | None = None,
        city: str | None = None,
        district: str | None = None,
        address: str | None = None,
        is_manual: int = 1,
    ) -> bool:
        """回写 cn_match 匹配结果.

        Args:
            record_id: 记录主键 id
            new_clean_name: 匹配后的 clean_name
            category: 语言分类
            country: 国家
            province: 省
            city: 市
            district: 区
            address: 地址
            is_manual: 是否手动录入标记

        Returns:
            更新成功返回 True，记录不存在返回 False
        """
        row = self.session.query(self.model).filter(self.model.id == record_id).first()
        if not row:
            return False
        setattr(row, "clean_name", new_clean_name)
        if country is not None:
            setattr(row, "country", country)
        if province is not None:
            setattr(row, "province", province)
        if city is not None:
            setattr(row, "city", city)
        if district is not None:
            setattr(row, "district", district)
        if address is not None:
            setattr(row, "address", address)
        if category is not None:
            setattr(row, "category", category)
        setattr(row, "is_manual", is_manual)
        self._finalize(commit=True)
        return True

    def _apply_auto_fields(
        self,
        row: TrialCompanyName,
        *,
        name: str,
        category: str | None,
        event_date: str | None,
        event_summary: str | None,
        is_manual: int,
    ) -> None:
        """将爬虫写入字段应用到已有行（``is_manual=0`` 时由 upsert 调用）。"""
        setattr(row, "name", name)
        setattr(row, "clean_name", name)
        setattr(row, "category", category)
        setattr(row, "event_date", event_date)
        setattr(row, "event_summary", event_summary)
        setattr(row, "is_manual", is_manual)

    @staticmethod
    def _dedupe_records_by_source_key(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """按 (third_party_id, source) 去重，同键保留列表中最后一条。"""
        by_key: dict[tuple[str, str], dict[str, Any]] = {}
        for rec in records:
            tpid = (rec.get("third_party_id") or "").strip()
            src = (rec.get("source") or "").strip()
            if not tpid or not src:
                continue
            by_key[(tpid, src)] = rec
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
        if not n or not tpid or not src:
            return "skipped"

        existing = self.get_or_none_by_source_key(tpid, src)
        if existing:
            if int(getattr(existing, "is_manual") or 0):
                return "skipped"
            self._apply_auto_fields(
                existing,
                name=n,
                category=rec.get("category"),
                event_date=rec.get("event_date"),
                event_summary=rec.get("event_summary"),
                is_manual=is_manual,
            )
            return "updated"

        self.session.add(
            self.model(
                name=n,
                clean_name=n,
                third_party_id=tpid,
                category=rec.get("category"),
                event_date=rec.get("event_date"),
                event_summary=rec.get("event_summary"),
                source=src,
                is_manual=is_manual,
            )
        )
        return "inserted"

    def _commit_with_retry(self, desc: str) -> None:
        """带锁与 database locked 重试的 commit。"""
        with _BATCH_COMMIT_LOCK:

            def _do_commit() -> None:
                self._finalize(commit=True)

            retry_on_database_lock(_do_commit, desc=desc)

    def upsert(
        self,
        name: str,
        third_party_id: str,
        source: str,
        *,
        category: str | None = None,
        event_date: str | None = None,
        event_summary: str | None = None,
        is_manual: int = 0,
    ) -> str:
        """按 (third_party_id, source) upsert 企业名称.

        - 已存在且 ``is_manual=1``：跳过，不覆盖
        - 已存在且 ``is_manual=0``：更新 name、clean_name、category、event_date、event_summary
        - 不存在：插入新行（clean_name 初始等于 name）

        Args:
            name: 企业名称
            third_party_id: 第三方数据源 ID
            source: 来源标识
            category: 语言分类
            event_date: 事件日期
            event_summary: 事件摘要
            is_manual: 是否手动录入

        Returns:
            "inserted" 表示新增，"updated" 表示更新，"skipped" 表示跳过
        """
        n = (name or "").strip()
        tpid = (third_party_id or "").strip()
        src = (source or "").strip()
        if not n or not tpid or not src:
            return "skipped"

        rec = {
            "name": n,
            "third_party_id": tpid,
            "source": src,
            "category": category,
            "event_date": event_date,
            "event_summary": event_summary,
        }

        result: str = "skipped"

        def _write() -> None:
            nonlocal result
            result = self._upsert_record_in_session(rec, is_manual=is_manual)
            if result == "skipped":
                return
            self._commit_with_retry("trials_company_name.upsert")

        try:
            with _BATCH_COMMIT_LOCK:
                retry_on_database_lock(_write, desc="trials_company_name.upsert")
        except IntegrityError:
            self.session.rollback()
            with _BATCH_COMMIT_LOCK:
                retry_on_database_lock(_write, desc="trials_company_name.upsert-retry")
        return result

    def batch_upsert(
        self,
        records: list[dict[str, Any]],
        *,
        is_manual: int = 0,
        max_retries: int = 5,
        retry_delay: float = 0.3,
    ) -> int:
        """批量 upsert 企业名称，所有记录在单个事务中提交.

        按 (third_party_id, source) 去重后逐条判断：
        - 存在且 is_manual=1 则跳过（仍计入返回条数）
        - 存在且 is_manual=0 则更新 name、clean_name、category、event_date、event_summary
        - 不存在则新增
        commit 使用进程内写锁 + database locked 重试；遇唯一约束冲突时 rollback 后逐条重试。

        Args:
            records: 记录字典列表，每项含 name/third_party_id/source/category/event_date/event_summary
            is_manual: 是否手动录入
            max_retries: database locked 时最大重试次数
            retry_delay: 重试间隔（秒）

        Returns:
            成功 upsert 的记录数
        """
        if not records:
            return 0

        deduped = self._dedupe_records_by_source_key(records)
        if not deduped:
            return 0

        count = self._batch_upsert_try_commit(
            deduped,
            is_manual=is_manual,
            max_retries=max_retries,
            retry_delay=retry_delay,
        )
        return count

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
            self._commit_with_retry("trials_company_name.batch_upsert")
            return n_ok

        written: list[int] = [0]

        def _batch_with_count() -> None:
            written[0] = _batch_write()

        try:
            with _BATCH_COMMIT_LOCK:
                retry_on_database_lock(
                    _batch_with_count,
                    desc="trials_company_name.batch_upsert",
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
                self._commit_with_retry("trials_company_name.batch_upsert-fallback")

            with _BATCH_COMMIT_LOCK:
                retry_on_database_lock(
                    _one,
                    desc="trials_company_name.batch_upsert-fallback",
                    max_retries=max_retries,
                    retry_delay=retry_delay,
                )
            if (rec.get("name") or "").strip() and (rec.get("third_party_id") or "").strip():
                count += 1
        return count
