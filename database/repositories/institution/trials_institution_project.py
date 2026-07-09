"""trials_institution_project -- Repository

机构名称汇总表 CRUD,查询,统计与 upsert

迁移自 ``apps/institution/database/trials_institution_project.py``
及 ``apps/investigator/database/trials_institution_project.py``

"""

from __future__ import annotations

import json
import threading
from collections import Counter
from typing import Any

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from database.models import TrialInstitutionProject
from database.repositories.base import BaseRepository, _chunked
from database.utils import retry_on_database_lock

# 多线程 worker 共写同一 SQLite 文件时串行化 commit，减轻 database is locked
_BATCH_COMMIT_LOCK = threading.RLock()


class TrialsInstitutionProjectRepository(BaseRepository[TrialInstitutionProject]):
    model = TrialInstitutionProject

    def list_by_category(self, category: str, limit: int = -1) -> list[TrialInstitutionProject]:

        return self.list_by(category=category, limit=limit if limit > 0 else 10000)

    def list_by_source(self, source: str, limit: int = -1) -> list[TrialInstitutionProject]:

        return self.list_by(source=source, limit=limit if limit > 0 else 10000)

    def count_all_names(self) -> int:
        """统计记录总数."""
        return self.count_all()

    def count_candidates(self, *, category: str, is_manual: int = 0) -> int:
        """按 category 与 is_manual 统计候选记录数."""
        return self.session.query(self.model).filter(self.model.category == category, self.model.is_manual == is_manual).count()

    def fetch_candidate_id_bounds(self, *, category: str, is_manual: int = 0) -> tuple[int, int]:
        """查询候选记录最小/最大 id。"""

        row = self.session.query(func.min(self.model.id), func.max(self.model.id)).filter(self.model.category == category, self.model.is_manual == is_manual).one()
        return int(row[0] or 0), int(row[1] or 0)

    def count_auto_names(self) -> int:
        """统计 ``is_manual=0`` 的记录数。"""
        return self.session.query(self.model).filter(self.model.is_manual == 0).count()

    def fetch_auto_names_keyset(self, start_idx: int, limit: int) -> list[dict[str, Any]]:
        """按序号区间 keyset 分页读取 ``is_manual=0`` 记录（避免大 OFFSET 全表扫描）。"""
        start_id = self.session.query(self.model.id).filter(self.model.is_manual == 0).order_by(self.model.id).offset(start_idx).limit(1).scalar()
        if start_id is None:
            return []
        rows = self.session.query(self.model).filter(self.model.is_manual == 0, self.model.id >= start_id).order_by(self.model.id).limit(limit).all()
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
            }
            for r in rows
        ]

    def fetch_all_names_range(self, offset: int, limit: int) -> list[dict[str, Any]]:
        """分页查询全部机构名称记录。"""
        rows = self.session.query(self.model).filter(self.model.is_manual == 0).order_by(self.model.id).offset(offset).limit(limit).all()
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
                "category": str(getattr(r, "category") or ""),
                "country": str(getattr(r, "country") or ""),
                "province": str(getattr(r, "province") or ""),
                "city": str(getattr(r, "city") or ""),
                "district": str(getattr(r, "district") or ""),
                "address": str(getattr(r, "address") or ""),
                "source": str(getattr(r, "source") or ""),
                "third_party_id": str(getattr(r, "third_party_id") or ""),
                "is_manual": int(getattr(r, "is_manual") or 0),
                "created_at": r.created_at,
                "updated_at": r.updated_at,
            }
            for r in rows
        ]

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
            offset: 偏移量
            limit: 限制条数
            category: 分类
            is_manual: 是否人工标记

        Returns:
            记录列表
        """
        rows = self.session.query(self.model).filter(self.model.category == category, self.model.is_manual == is_manual).order_by(self.model.id).offset(offset).limit(limit).all()

        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
                "category": str(getattr(r, "category") or ""),
                "country": str(getattr(r, "country") or ""),
                "province": str(getattr(r, "province") or ""),
                "city": str(getattr(r, "city") or ""),
                "district": str(getattr(r, "district") or ""),
                "address": str(getattr(r, "address") or ""),
                "source": str(getattr(r, "source") or ""),
                "third_party_id": str(getattr(r, "third_party_id") or ""),
                "is_manual": int(getattr(r, "is_manual") or 0),
                "created_at": r.created_at,
                "updated_at": r.updated_at,
            }
            for r in rows
        ]

    def fetch_candidate_clean_name_groups(
        self,
        *,
        category: str,
        is_manual: int = 0,
    ) -> list[dict[str, Any]]:
        """按 clean_name 分组读取候选名称。"""

        rows = (
            self.session.query(self.model.clean_name, func.count(self.model.id).label("count"))
            .filter(
                self.model.category == category,
                self.model.is_manual == is_manual,
                func.trim(func.coalesce(self.model.clean_name, "")) != "",
            )
            .group_by(self.model.clean_name)
            .order_by(self.model.clean_name)
            .all()
        )
        return [{"clean_name": str(r[0] or "").strip(), "count": int(r[1] or 0)} for r in rows if r[0]]

    def list_pending_statistic_groups(
        self,
        *,
        top_region_limit: int = 30,
    ) -> list[dict[str, Any]]:
        """按 clean_name 汇总待处理机构名称统计数据.

        处理 ``is_manual=0`` 且 ``clean_name`` 非空的项目记录，按名称分组后计算项目数、
        分类分布、来源分布、地区分布和样例字段，返回可直接写入统计表的字典行。

        Args:
            top_region_limit: 省/市/区县分布 JSON 最多保留的取值数量。

        Returns:
            待处理机构名称统计行列表。
        """
        rows = (
            self.session.query(
                self.model.clean_name,
                self.model.source,
            )
            .filter(
                self.model.is_manual == 0,
                func.trim(func.coalesce(self.model.clean_name, "")) != "",
            )
            .order_by(self.model.clean_name, self.model.id)
            .all()
        )

        groups: dict[str, dict[str, Any]] = {}
        for row in rows:
            clean_name = str(row[0] or "").strip()
            if not clean_name:
                continue
            group = groups.get(clean_name)
            if group is None:
                group = self._new_pending_statistic_group(clean_name)
                groups[clean_name] = group
            self._update_pending_statistic_group(
                group,
                source=str(row[1] or "").strip(),
            )

        return [
            self._build_pending_statistic_row(group, top_region_limit=top_region_limit)
            for group in groups.values()
        ]

    @staticmethod
    def _new_pending_statistic_group(clean_name: str) -> dict[str, Any]:
        """创建待处理统计分组累加器。"""
        return {
            "clean_name": clean_name,
            "project_count": 0,
            "cde_trial_count": 0,
            "ctr_trial_count": 0,
        }

    @staticmethod
    def _update_pending_statistic_group(
        group: dict[str, Any],
        *,
        source: str,
    ) -> None:
        """把一条项目记录累加到待处理统计分组。"""
        group["project_count"] += 1
        if source == "cde_trial":
            group["cde_trial_count"] += 1
        elif source == "ctr_trial":
            group["ctr_trial_count"] += 1

    @staticmethod
    def _build_pending_statistic_row(
        group: dict[str, Any],
        *,
        top_region_limit: int,
    ) -> dict[str, Any]:
        """将待处理统计累加器转换为统计表写入行。"""
        return {
            "clean_name": str(group["clean_name"]),
            "project_count": group["project_count"],
            "cde_trial_count": group["cde_trial_count"],
            "ctr_trial_count": group["ctr_trial_count"],
        }

    @staticmethod
    def _most_common_counter_key(counter: Counter[str]) -> str | None:
        """按次数倒序、字符串升序取分布中的稳定主值。"""
        ordered = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
        if not ordered:
            return None
        return ordered[0][0]

    @staticmethod
    def _counter_to_json(counter: Counter[str], *, limit: int | None = None) -> str | None:
        """将分布计数转换为稳定排序的 JSON 对象字符串。"""
        ordered = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
        if limit is not None:
            ordered = ordered[: max(1, limit)]
        if not ordered:
            return None
        data = {key: count for key, count in ordered}
        return json.dumps(data, ensure_ascii=False, separators=(",", ":"))

    def count_candidate_region_groups(self, *, category: str, is_manual: int = 0) -> int:
        """按 clean_name + province + source 统计候选分组数。"""
        subquery = (
            self.session.query(
                self.model.clean_name.label("clean_name"),
                self.model.province.label("province"),
                self.model.source.label("source"),
            )
            .filter(
                self.model.category == category,
                self.model.is_manual == is_manual,
                func.trim(func.coalesce(self.model.clean_name, "")) != "",
            )
            .group_by(self.model.clean_name, self.model.province, self.model.source)
            .subquery()
        )
        return int(self.session.query(func.count()).select_from(subquery).scalar() or 0)

    def fetch_candidate_region_groups(
        self,
        offset: int,
        limit: int,
        *,
        category: str,
        is_manual: int = 0,
    ) -> list[dict[str, Any]]:
        """按 clean_name + province + source 分组读取相似度候选。

        Args:
            offset: 分组分页偏移量。
            limit: 分组分页条数。
            category: 名称分类。
            is_manual: 是否人工维护。

        Returns:
            分组代表记录列表，每项含 clean_name/province/source/样本字段/project_count。
        """
        rows = (
            self.session.query(
                self.model.clean_name,
                self.model.province,
                self.model.source,
                func.min(self.model.city).label("sample_city"),
                func.min(self.model.district).label("sample_district"),
                func.min(self.model.name).label("sample_name"),
                func.min(self.model.third_party_id).label("sample_third_party_id"),
                func.count(self.model.id).label("project_count"),
            )
            .filter(
                self.model.category == category,
                self.model.is_manual == is_manual,
                func.trim(func.coalesce(self.model.clean_name, "")) != "",
            )
            .group_by(self.model.clean_name, self.model.province, self.model.source)
            .order_by(self.model.clean_name, self.model.province, self.model.source)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            {
                "clean_name": str(row[0] or "").strip(),
                "province": str(row[1] or "").strip(),
                "source": str(row[2] or "").strip(),
                "city": str(row[3] or "").strip(),
                "district": str(row[4] or "").strip(),
                "name": str(row[5] or "").strip(),
                "third_party_id": str(row[6] or "").strip(),
                "project_count": int(row[7] or 0),
            }
            for row in rows
        ]

    def fetch_candidates_after_id(
        self,
        *,
        last_id: int,
        limit: int,
        category: str,
        is_manual: int = 0,
    ) -> list[dict[str, Any]]:
        """按 id keyset 分页读取候选记录，避免 OFFSET 与更新 is_manual 互相影响。"""
        rows = (
            self.session.query(self.model)
            .filter(
                self.model.category == category,
                self.model.is_manual == is_manual,
                self.model.id > last_id,
            )
            .order_by(self.model.id)
            .limit(limit)
            .all()
        )

        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
                "category": str(getattr(r, "category") or ""),
                "country": str(getattr(r, "country") or ""),
                "province": str(getattr(r, "province") or ""),
                "city": str(getattr(r, "city") or ""),
                "district": str(getattr(r, "district") or ""),
                "address": str(getattr(r, "address") or ""),
                "source": str(getattr(r, "source") or ""),
                "third_party_id": str(getattr(r, "third_party_id") or ""),
                "is_manual": int(getattr(r, "is_manual") or 0),
                "created_at": r.created_at,
                "updated_at": r.updated_at,
            }
            for r in rows
        ]

    def fetch_candidates_id_range_after_id(
        self,
        *,
        start_id: int,
        end_id: int,
        last_id: int,
        limit: int,
        category: str,
        is_manual: int = 0,
    ) -> list[dict[str, Any]]:
        """在固定 id 区间内按 keyset 分页读取候选记录。"""
        lower_id = max(start_id - 1, last_id)
        rows = (
            self.session.query(self.model)
            .filter(
                self.model.category == category,
                self.model.is_manual == is_manual,
                self.model.id > lower_id,
                self.model.id <= end_id,
            )
            .order_by(self.model.id)
            .limit(limit)
            .all()
        )

        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
                "category": str(getattr(r, "category") or ""),
                "country": str(getattr(r, "country") or ""),
                "province": str(getattr(r, "province") or ""),
                "city": str(getattr(r, "city") or ""),
                "district": str(getattr(r, "district") or ""),
                "address": str(getattr(r, "address") or ""),
                "source": str(getattr(r, "source") or ""),
                "third_party_id": str(getattr(r, "third_party_id") or ""),
                "is_manual": int(getattr(r, "is_manual") or 0),
                "created_at": r.created_at,
                "updated_at": r.updated_at,
            }
            for r in rows
        ]

    def fetch_grouped_clean_names(
        self,
        *,
        category: str,
        is_manual: int,
        min_count: int = 0,
    ) -> list[dict[str, Any]]:
        """按 clean_name 分组查询记录列表.

        Args:
            category: 分类
            is_manual: 是否人工标记
            min_count: 分组最小条数

        Returns:
            每个分组含 clean_name 和 count
        """

        rows = (
            self.session.query(self.model.clean_name, func.count(self.model.id).label("count"))
            .filter(
                self.model.category == category,
                self.model.is_manual == is_manual,
                func.trim(func.coalesce(self.model.clean_name, "")).isnot(None),
                func.trim(func.coalesce(self.model.clean_name, "")) != "",
                self.model.source == "cde_trial",
            )
            .group_by(self.model.clean_name)
            .having(func.count(self.model.id) >= min_count)
            .order_by(func.count(self.model.id).desc(), self.model.clean_name)
            .all()
        )

        return [{"clean_name": r[0], "count": r[1]} for r in rows if r[0]]

    def fetch_names_by_clean_names(
        self,
        clean_names: list[str],
        *,
        category: str = "cn_pure",
        is_manual: int = 0,
    ) -> list[dict[str, str]]:
        """按 clean_name 列表批量查询 name 值。

        Args:
            clean_names: 待查询的 clean_name 列表。
            category: 名称分类，默认 ``"cn_pure"``。
            is_manual: 是否人工录入，默认 0。

        Returns:
            字典列表，每项含 clean_name、name。
        """
        if not clean_names:  # 空列表直接返回
            return []

        rows = (
            self.session.query(self.model.clean_name, self.model.name)
            .filter(
                self.model.clean_name.in_(clean_names),
                self.model.category == category,
                self.model.is_manual == is_manual,
            )
            .all()
        )
        return [{"clean_name": str(r[0] or "").strip(), "name": str(r[1] or "").strip()} for r in rows]

    def find_payload_by_name(self, *, name: str) -> dict[str, str | None] | None:

        inst = self.get_or_none(name=(name or "").strip())
        if not inst:
            return None
        return {
            "institution_clean_name": str(getattr(inst, "clean_name") or "") or None,
            "country": str(getattr(inst, "country") or "") or None,
            "province": str(getattr(inst, "province") or "") or None,
            "city": str(getattr(inst, "city") or "") or None,
            "district": str(getattr(inst, "district") or "") or None,
            "address": str(getattr(inst, "address") or "") or None,
        }

    def update_location_fields(
        self,
        *,
        record_id: int,
        country: str | None = None,
        province: str | None = None,
        city: str | None = None,
        district: str | None = None,
        only_when_not_manual: bool = True,
    ) -> int:
        """回写 country/province/city/district."""
        inst = self.session.get(self.model, record_id)
        if not inst:
            return 0
        if only_when_not_manual and int(getattr(inst, "is_manual") or 0):
            return 0
        if country is not None:
            setattr(inst, "country", country)
        if province is not None:
            setattr(inst, "province", province)
        if city is not None:
            setattr(inst, "city", city)
        if district is not None:
            setattr(inst, "district", district)
        self._finalize(commit=True)
        return 1

    def update_name_clean_name(self, record_id: int, clean_name: str, *, category: str | None = None) -> None:
        """更新 clean_name；传入 category 时与 clean_name 同一事务写回。"""
        inst = self.session.get(self.model, record_id)
        if inst:
            setattr(inst, "clean_name", clean_name)
            if category is not None:
                setattr(inst, "category", category)
            self._finalize(commit=True)

    def update_name_category(self, record_id: int, category: str) -> None:

        inst = self.session.get(self.model, record_id)
        if inst:
            setattr(inst, "category", category)
            self._finalize(commit=True)

    def _commit_with_retry(self, desc: str, *, max_retries: int = 5, retry_delay: float = 0.3) -> None:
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

    def batch_update_normalize(
        self,
        updates: list[dict[str, Any]],
        *,
        max_retries: int = 5,
        retry_delay: float = 0.3,
    ) -> tuple[int, int]:
        """批量回写 ``clean_name`` 与 ``category``（单事务 commit）。

        Args:
            updates: 每项含 ``id``、``clean_name``、``category``。
            max_retries: database locked 时最大重试次数。
            retry_delay: 重试间隔（秒）。

        Returns:
            ``(updated, skipped)`` — updated 为成功更新条数。
        """
        if not updates:
            return 0, 0

        ids = [int(u["id"]) for u in updates if u.get("id") is not None]
        if not ids:
            return 0, len(updates)

        instance_map: dict[int, TrialInstitutionProject] = {}
        for chunk in _chunked(ids, 500):
            for inst in self.session.query(self.model).filter(self.model.id.in_(chunk)).all():
                instance_map[int(inst.id)] = inst  # pyrefly: ignore

        updated = 0
        skipped = 0
        for item in updates:
            record_id = int(item.get("id") or 0)
            inst = instance_map.get(record_id)
            if inst is None or int(getattr(inst, "is_manual") or 0):
                skipped += 1
                continue
            setattr(inst, "clean_name", item.get("clean_name"))
            setattr(inst, "category", item.get("category"))
            updated += 1

        if updated:
            self._commit_with_retry(
                "trials_institution_project.batch_update_normalize",
                max_retries=max_retries,
                retry_delay=retry_delay,
            )
        return updated, skipped

    def update_name_clean_name_and_manual(self, record_id: int, clean_name: str, is_manual: int = 1) -> None:
        """更新指定记录的清洗名称和人工标志。"""
        inst = self.session.get(self.model, record_id)
        if inst:
            setattr(inst, "clean_name", clean_name)
            setattr(inst, "is_manual", is_manual)
            self._finalize(commit=True)

    def update_name_location_and_manual(
        self,
        record_id: int,
        *,
        clean_name: str | None = None,
        country: str | None = None,
        province: str | None = None,
        city: str | None = None,
        district: str | None = None,
        address: str | None = None,
        is_manual: int = 1,
        mark_manual: bool = True,
    ) -> None:
        """按 id 更新 clean_name + 位置信息；``mark_manual=True`` 时置 ``is_manual``."""
        inst = self.session.get(self.model, record_id)
        if not inst:
            return
        if clean_name is not None:
            setattr(inst, "clean_name", clean_name)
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
        if mark_manual:
            setattr(inst, "is_manual", is_manual)
        self._finalize(commit=True)

    def bulk_update_by_clean_name(
        self,
        *,
        old_clean_name: str,
        new_clean_name: str,
        country: str | None,
        province: str | None,
        city: str | None,
        district: str | None,
        address: str | None,
        is_manual: int = 1,
    ) -> int:
        """按 old_clean_name 批量更新."""
        o = (old_clean_name or "").strip()
        n = (new_clean_name or "").strip()
        if not o or not n:
            return 0
        rows = (
            self.session.query(self.model)
            .filter(
                self.model.clean_name == o,
                self.model.is_manual == 0,
                self.model.category == "cn_pure",
            )
            .all()
        )
        count = 0
        for inst in rows:
            setattr(inst, "clean_name", n)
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
            setattr(inst, "is_manual", is_manual)
            count += 1
        self._finalize(commit=True)
        return count

    def bulk_update_cn_match_by_clean_name(
        self,
        *,
        old_clean_name: str,
        new_clean_name: str | None,
        country: str | None,
        province: str | None,
        city: str | None,
        district: str | None,
        address: str | None,
        category: str = "cn_pure",
        mark_manual: bool = True,
    ) -> int:
        """按 clean_name 批量写回中文标准匹配结果。

        ``mark_manual=True`` 时将命中行的 ``is_manual`` 置 1；否则只更新机构字段。
        """
        old_value = (old_clean_name or "").strip()
        if not old_value:
            return 0

        values: dict[str, Any] = {}
        if mark_manual:
            values["is_manual"] = 1
        if new_clean_name is not None:
            values["clean_name"] = new_clean_name
        if country is not None:
            values["country"] = country
        if province is not None:
            values["province"] = province
        if city is not None:
            values["city"] = city
        if district is not None:
            values["district"] = district
        if address is not None:
            values["address"] = address
        if not values:
            return 0

        updated = (
            self.session.query(self.model)
            .filter(
                self.model.clean_name == old_value,
                self.model.category == category,
                self.model.is_manual == 0,
            )
            .update(values, synchronize_session=False)  # pyrefly: ignore
        )
        if updated:
            self._commit_with_retry("trials_institution_project.bulk_update_cn_match_by_clean_name")
        return updated or 0

    def bulk_update_cn_match_by_clean_region(
        self,
        *,
        old_clean_name: str,
        source_province: str,
        new_clean_name: str | None,
        country: str | None,
        province: str | None,
        city: str | None,
        district: str | None,
        address: str | None,
        category: str = "cn_pure",
        mark_manual: bool = True,
        source_city: str | None = None,
        strict_city: bool = False,
    ) -> int:
        """按 clean_name + source_province 批量写回中文标准匹配结果。

        Args:
            old_clean_name: 待替换的项目机构 clean_name。
            source_province: 来源项目机构省份，自动落库必须非空。
            new_clean_name: 标准机构 clean_name。
            country: 标准国家。
            province: 标准省份。
            city: 标准城市。
            district: 标准区县。
            address: 标准地址。
            category: 项目机构分类。
            mark_manual: 是否置 is_manual=1。
            source_city: 来源项目机构城市。
            strict_city: 是否额外按来源城市过滤。

        Returns:
            实际更新行数。
        """
        old_value = (old_clean_name or "").strip()
        src_province = (source_province or "").strip()
        if not old_value or not src_province:
            return 0

        values: dict[str, Any] = {}
        if mark_manual:
            values["is_manual"] = 1
        if new_clean_name is not None:
            values["clean_name"] = new_clean_name
        if country is not None:
            values["country"] = country
        if province is not None:
            values["province"] = province
        if city is not None:
            values["city"] = city
        if district is not None:
            values["district"] = district
        if address is not None:
            values["address"] = address
        if not values:
            return 0

        query = self.session.query(self.model).filter(
            self.model.clean_name == old_value,
            self.model.category == category,
            self.model.is_manual == 0,
            self.model.province == src_province,
        )
        src_city = (source_city or "").strip()
        if strict_city and src_city:
            query = query.filter(self.model.city == src_city)
        updated = query.update(values, synchronize_session=False)  # pyrefly: ignore
        if updated:
            self._commit_with_retry("trials_institution_project.bulk_update_cn_match_by_clean_region")
        return updated or 0

    def batch_update_location_fields(
        self,
        updates: list[dict[str, Any]],
        *,
        max_retries: int = 5,
        retry_delay: float = 0.3,
    ) -> tuple[int, int]:
        """批量回写地址解析结果，单事务提交。"""
        if not updates:
            return 0, 0

        ids = [int(u["id"]) for u in updates if u.get("id") is not None]
        if not ids:
            return 0, len(updates)

        instance_map: dict[int, TrialInstitutionProject] = {}
        for chunk in _chunked(ids, 500):
            for inst in self.session.query(self.model).filter(self.model.id.in_(chunk)).all():
                instance_map[int(inst.id)] = inst  # pyrefly: ignore

        updated = 0
        skipped = 0
        for item in updates:
            record_id = int(item.get("id") or 0)
            inst = instance_map.get(record_id)
            if inst is None or int(getattr(inst, "is_manual") or 0):
                skipped += 1
                continue
            if item.get("country") is not None:
                setattr(inst, "country", item.get("country"))
            if item.get("province") is not None:
                setattr(inst, "province", item.get("province"))
            if item.get("city") is not None:
                setattr(inst, "city", item.get("city"))
            if item.get("district") is not None:
                setattr(inst, "district", item.get("district"))
            updated += 1

        if updated:
            self._commit_with_retry(
                "trials_institution_project.batch_update_location_fields",
                max_retries=max_retries,
                retry_delay=retry_delay,
            )
        return updated, skipped

    def update_names_by_clean_name_to_standard(
        self,
        *,
        old_clean_name: str,
        new_clean_name: str,
        country: str | None,
        province: str | None,
        city: str | None,
        district: str | None,
        address: str | None,
        is_manual: int = 1,
        auto_commit: bool = True,
    ) -> int:
        """把某个 clean_name 的记录同步到标准机构字段."""
        return self.bulk_update_by_clean_name(
            old_clean_name=old_clean_name,
            new_clean_name=new_clean_name,
            country=country,
            province=province,
            city=city,
            district=district,
            address=address,
            is_manual=is_manual,
        )

    def upsert_record(
        self,
        name: str,
        source: str,
        third_party_id: str,
        clean_name: str | None = None,
        category: str | None = None,
        country: str | None = None,
        province: str | None = None,
        city: str | None = None,
        district: str | None = None,
        address: str | None = None,
        is_manual: int = 0,
        commit: bool = True,
    ) -> str:
        """按 (name, third_party_id, source) upsert.

        is_manual=1 的已有记录不会自动覆盖.

        Returns:
            "inserted" 表示新增记录，"updated" 表示更新已有记录，
            "skipped" 表示 name 为空或遇到 is_manual=1 的记录
        """
        n = (name or "").strip()
        if not n:
            return "skipped"
        existing = self.get_or_none(name=n, third_party_id=third_party_id, source=source)

        if existing:
            if int(getattr(existing, "is_manual") or 0):
                return "skipped"  # 不覆盖手动维护的记录

            if clean_name is not None:
                setattr(existing, "clean_name", clean_name)

            if category is not None:
                setattr(existing, "category", category)

            if country is not None:
                setattr(existing, "country", country)

            if province is not None:
                setattr(existing, "province", province)

            if city is not None:
                setattr(existing, "city", city)

            if district is not None:
                setattr(existing, "district", district)

            if address is not None:
                setattr(existing, "address", address)
            setattr(existing, "is_manual", is_manual)

            self._finalize(commit=commit)
            return "updated"
        else:
            self.session.add(
                self.model(
                    name=n,
                    clean_name=clean_name,
                    category=category,
                    country=country,
                    province=province,
                    city=city,
                    district=district,
                    address=address,
                    source=source,
                    third_party_id=third_party_id,
                    is_manual=is_manual,
                )
            )

            self._finalize(commit=commit)
            return "inserted"

    @staticmethod
    def _dedupe_records_by_unique_key(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """按 (name, third_party_id, source) 去重，同键保留列表中最后一条。"""
        by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
        for rec in records:
            name = (rec.get("name") or "").strip()
            tpid = (rec.get("third_party_id") or "").strip()
            src = (rec.get("source") or "").strip()
            if not name or not tpid or not src:
                continue
            by_key[(name, tpid, src)] = rec
        return list(by_key.values())

    def _apply_auto_fields(
        self,
        row: TrialInstitutionProject,
        *,
        rec: dict[str, Any],
        is_manual: int,
    ) -> None:
        """将爬虫写入字段应用到已有行（``is_manual=0`` 时由 upsert 调用）。"""
        if rec.get("clean_name") is not None:
            setattr(row, "clean_name", rec.get("clean_name"))
        if rec.get("category") is not None:
            setattr(row, "category", rec.get("category"))
        if rec.get("country") is not None:
            setattr(row, "country", rec.get("country"))
        if rec.get("province") is not None:
            setattr(row, "province", rec.get("province"))
        if rec.get("city") is not None:
            setattr(row, "city", rec.get("city"))
        if rec.get("district") is not None:
            setattr(row, "district", rec.get("district"))
        if rec.get("address") is not None:
            setattr(row, "address", rec.get("address"))
        setattr(row, "is_manual", is_manual)

    def _upsert_record_in_session(
        self,
        rec: dict[str, Any],
        *,
        is_manual: int,
        existing_map: dict[tuple[Any, ...], TrialInstitutionProject] | None = None,
    ) -> str:
        """在当前 session 内 upsert 单条（不 commit）。"""
        name = (rec.get("name") or "").strip()
        tpid = (rec.get("third_party_id") or "").strip()
        src = (rec.get("source") or "").strip()
        if not name or not tpid or not src:
            return "skipped"

        key = (name, tpid, src)
        if existing_map is not None:
            existing = existing_map.get(key)
        else:
            existing = self.get_or_none(name=name, third_party_id=tpid, source=src)

        if existing:
            if int(getattr(existing, "is_manual") or 0):
                return "skipped"
            self._apply_auto_fields(existing, rec=rec, is_manual=is_manual)
            return "updated"

        instance = self.model(
            name=name,
            clean_name=rec.get("clean_name"),
            category=rec.get("category"),
            country=rec.get("country"),
            province=rec.get("province"),
            city=rec.get("city"),
            district=rec.get("district"),
            address=rec.get("address"),
            source=src,
            third_party_id=tpid,
            is_manual=is_manual,
        )
        self.session.add(instance)
        if existing_map is not None:
            existing_map[key] = instance
        return "inserted"

    def batch_upsert_records(
        self,
        records: list[dict[str, Any]],
        *,
        is_manual: int = 0,
        max_retries: int = 5,
        retry_delay: float = 0.3,
    ) -> tuple[int, int]:
        """批量 upsert 机构名称，单事务 commit.

        按 (name, third_party_id, source) 去重后批量预加载已存在行：
        - 存在且 ``is_manual=1`` 则跳过
        - 存在且 ``is_manual=0`` 则更新字段
        - 不存在则新增

        Returns:
            ``(written, skipped)`` — written 为新增+更新条数，skipped 为跳过条数。
        """
        if not records:
            return 0, 0

        deduped = self._dedupe_records_by_unique_key(records)
        if not deduped:
            return 0, 0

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
    ) -> tuple[int, int]:
        """尝试批量写入；失败时 rollback 后逐条写入。"""

        def _batch_write() -> tuple[int, int]:
            existing_map = self._load_existing_for_upsert(
                deduped,
                ["name", "third_party_id", "source"],
            )
            written = 0
            skipped = 0
            for rec in deduped:
                result = self._upsert_record_in_session(
                    rec,
                    is_manual=is_manual,
                    existing_map=existing_map,
                )
                if result == "skipped":
                    skipped += 1
                else:
                    written += 1
            self._commit_with_retry("trials_institution_project.batch_upsert")
            return written, skipped

        result: list[tuple[int, int]] = [(0, 0)]

        def _batch_with_count() -> None:
            result[0] = _batch_write()

        try:
            with _BATCH_COMMIT_LOCK:
                retry_on_database_lock(
                    _batch_with_count,
                    desc="trials_institution_project.batch_upsert",
                    max_retries=max_retries,
                    retry_delay=retry_delay,
                )
            return result[0]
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
    ) -> tuple[int, int]:
        """逐条 upsert 并各自 commit（批量唯一约束冲突后的回退）。"""
        written = 0
        skipped = 0
        for rec in deduped:

            def _write_one() -> None:
                nonlocal written, skipped
                result = self._upsert_record_in_session(rec, is_manual=is_manual)
                if result == "skipped":
                    skipped += 1
                    return
                written += 1
                self._commit_with_retry("trials_institution_project.batch_upsert-fallback")

            with _BATCH_COMMIT_LOCK:
                retry_on_database_lock(
                    _write_one,
                    desc="trials_institution_project.batch_upsert-fallback",
                    max_retries=max_retries,
                    retry_delay=retry_delay,
                )
        return written, skipped
