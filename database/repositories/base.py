"""Repository 基类 — 通用 CRUD 操作。

所有具体 Repository 继承此类，自动获得 ``get_by_id``、``count_all``、``list_all``、``delete``

等方法，并可覆写或新增表专属查询。

"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any, Generic, TypeVar

from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from database import BaseModel
from database.utils import retry_on_database_lock

M = TypeVar("M", bound="BaseModel")

# 单次 IN 查询的最大参数个数，避免 SQLite 变量上限（默认约 999）
_IN_QUERY_CHUNK = 500


def _chunked(items: list[Any], size: int) -> Iterator[list[Any]]:
    """将列表按固定大小切片，用于分批 IN 查询。

    Args:
        items: 待切片的列表。
        size: 每片最大元素数。

    Yields:
        子列表，最后一片可能不足 size。
    """
    for start in range(0, len(items), size):
        yield items[start : start + size]


class BaseRepository(Generic[M]):
    """泛型 Repository 基类。

    用法：

        class CdeTrialRepository(BaseRepository[CdeTrial]):

            model = CdeTrial

            def find_by_status(self, status: str) -> list[CdeTrial]: ...

    """

    model: type[M]

    """子类必须指定此属性为对应的 Model 类。"""

    # 数据库锁重试配置（子类可覆写）
    _db_max_retries: int = 5
    _db_retry_delay: float = 0.3

    def __init__(self, session: Session) -> None:
        self.session = session

    # ── 基础查询 ──

    def get_by_id(self, obj_id: int) -> M | None:
        """按主键 ID 查询单条记录。

        Args:
            obj_id: 主键值。

        Returns:
            模型实例，不存在时返回 ``None``。
        """
        return self.session.get(self.model, obj_id)

    def get_or_none(self, **filters: Any) -> M | None:
        """按字段条件查询单条记录，不存在时返回 ``None``。

        Args:
            **filters: 字段名=值的筛选条件（如 ``acceptid_code="xxx"``）。

        Returns:
            第一条匹配的模型实例，或 ``None``。
        """
        stmt = select(self.model).filter_by(**filters).limit(1)

        return self.session.execute(stmt).scalar_one_or_none()

    def exists(self, **filters: Any) -> bool:
        """判断是否存在匹配条件的记录。

        Args:
            **filters: 字段名=值的筛选条件。

        Returns:
            存在返回 ``True``，否则 ``False``。
        """
        stmt = select(self.model).filter_by(**filters)

        return self.session.execute(stmt).first() is not None

    def count_all(self) -> int:
        """统计该表的总记录数。

        Returns:
            总行数。
        """
        stmt = select(func.count()).select_from(self.model)

        return self.session.execute(stmt).scalar() or 0

    def count(self, **filters: Any) -> int:
        """按条件统计记录数。

        Args:
            **filters: 字段名=值的筛选条件。

        Returns:
            匹配条件的行数。
        """
        stmt = select(func.count()).select_from(self.model).filter_by(**filters)

        return self.session.execute(stmt).scalar() or 0

    def list_all(self, offset: int = 0, limit: int = 100, order_by: str | None = "id") -> list[M]:
        """分页列出所有记录。

        Args:
            offset: 偏移量，默认 0。
            limit: 返回条数上限，默认 100。传 ``-1`` 表示不限制。
            order_by: 排序列名，默认 ``"id"``。传 ``None`` 不排序。

        Returns:
            模型实例列表。
        """
        stmt = select(self.model)
        if limit >= 0:
            stmt = stmt.offset(offset).limit(limit)
        else:
            stmt = stmt.offset(offset)

        if order_by:
            col = getattr(self.model, order_by, None)

            if col is not None:
                stmt = stmt.order_by(col)

        return list(self.session.execute(stmt).scalars().all())

    def list_by(self, offset: int = 0, limit: int = 100, **filters: Any) -> list[M]:
        """按条件分页查询记录列表。

        Args:
            offset: 偏移量，默认 0。
            limit: 返回条数上限，默认 100。传 ``-1`` 表示不限制。
            **filters: 字段名=值的筛选条件。

        Returns:
            匹配条件的模型实例列表。
        """
        stmt = select(self.model).filter_by(**filters)
        if limit >= 0:
            stmt = stmt.offset(offset).limit(limit)
        else:
            stmt = stmt.offset(offset)

        return list(self.session.execute(stmt).scalars().all())

    # ── 写入操作 ──

    def _finalize(self, *, commit: bool) -> None:
        """统一收尾：``commit=True`` 时提交（含数据库锁重试），否则仅 ``flush``。

        允许调用方（如 ``session_scope`` 块）传 ``commit=False`` 以由外层
        统一提交，从而保证整块写操作的事务原子性。

        Args:
            commit: 是否立即提交。
        """
        if commit:
            try:
                retry_on_database_lock(
                    self.session.commit,
                    desc=getattr(self.model, "__tablename__", "db"),
                    max_retries=self._db_max_retries,
                    retry_delay=self._db_retry_delay,
                )
            except Exception:
                self.session.rollback()
                raise
        else:
            self.session.flush()

    def create(self, *, commit: bool = True, **kwargs: Any) -> M:
        """创建一条新记录。

        Args:
            commit: 是否立即提交，默认 ``True``；传 ``False`` 仅 flush 由外层提交。
            **kwargs: 模型字段名=值的键值对。

        Returns:
            已持久化的模型实例（含自增 ID）。
        """
        instance = self.model(**kwargs)

        self.session.add(instance)

        self._finalize(commit=commit)

        return instance

    def create_batch(self, instances: Sequence[M], *, commit: bool = True) -> list[M]:
        """批量创建记录。

        Args:
            instances: 模型实例的可迭代序列。
            commit: 是否立即提交，默认 ``True``。

        Returns:
            已持久化的模型实例列表。
        """
        self.session.add_all(instances)

        self._finalize(commit=commit)

        return list(instances)

    def update(self, instance: M, *, commit: bool = True, **kwargs: Any) -> M:
        """更新已存在记录的指定字段。

        Args:
            instance: 需更新的模型实例（必须已持久化）。
            commit: 是否立即提交，默认 ``True``。
            **kwargs: 要更新的字段名=新值。

        Returns:
            更新后的模型实例。
        """
        for k, v in kwargs.items():
            setattr(instance, k, v)

        self._finalize(commit=commit)

        return instance

    def delete(self, instance: M, *, commit: bool = True) -> None:
        """删除一条记录。

        Args:
            instance: 需删除的模型实例（必须已持久化）。
            commit: 是否立即提交，默认 ``True``。
        """
        self.session.delete(instance)
        self._finalize(commit=commit)

    def delete_by_id(self, obj_id: int, *, commit: bool = True) -> bool:
        """按主键 ID 删除记录。

        Args:
            obj_id: 主键值。
            commit: 是否立即提交，默认 ``True``。

        Returns:
            删除成功返回 ``True``，ID 不存在返回 ``False``。
        """
        instance = self.get_by_id(obj_id)

        if instance is None:
            return False

        self.session.delete(instance)
        self._finalize(commit=commit)

        return True

    # ── 批量 upsert ──

    def merge_instance(self, model_instance: M, *, commit: bool = True) -> M:
        """按主键插入或更新一条记录（``session.merge``）。

        注意：``merge`` 仅按**主键**匹配。若业务唯一键不是主键，
        应使用 ``batch_upsert`` 方法。

        Args:
            model_instance: 待持久化的模型实例（含主键）。
            commit: 是否立即提交，默认 ``True``。

        Returns:
            合并后的模型实例。
        """
        merged = self.session.merge(model_instance)

        self._finalize(commit=commit)

        return merged

    # ── 批量 upsert（按业务唯一键） ──

    def batch_upsert(
        self,
        data_list: list[dict[str, Any] | None],
        unique_keys: list[str],
        *,
        commit: bool = True,
    ) -> tuple[int, int]:
        """按 ``unique_keys`` 批量插入或更新。

        对每行数据，按 unique_keys 查找已存在行；存在则更新字段，不存在则创建新行。

        Args:
            data_list: 每项为 model 字段的 ``dict``（键名与 Model 列属性一致）；
                ``None`` 值将被跳过（不计入 written，计入 skipped）。
            unique_keys: 用于定位已存在行的字段名列表（如 ``["acceptid_code"]``）。
            commit: 处理完所有行后是否自动提交，默认 ``True``。

        Returns:
            ``(written, skipped)`` — written 为新增+更新行数，skipped 为跳过行数。
        """
        valid_rows = [data for data in data_list if data is not None]
        skipped = len(data_list) - len(valid_rows)

        # 一次性批量加载已存在行，避免逐行 SELECT 的 N+1 查询
        existing_map = self._load_existing_for_upsert(valid_rows, unique_keys)

        written = 0
        for data in valid_rows:
            if not all(k in data for k in unique_keys):
                # 缺少唯一键无法定位，按新增处理
                self.session.add(self.model(**data))
                written += 1
                continue
            key = tuple(data[k] for k in unique_keys)
            existing = existing_map.get(key)
            if existing is not None:
                for k, v in data.items():
                    setattr(existing, k, v)
            else:
                instance = self.model(**data)
                self.session.add(instance)
                # 缓存本批新增实例，使同批次重复唯一键合并到同一行
                existing_map[key] = instance
            written += 1

        self._finalize(commit=commit)
        return written, skipped

    def _load_existing_for_upsert(
        self,
        rows: list[dict[str, Any]],
        unique_keys: list[str],
    ) -> dict[tuple[Any, ...], M]:
        """按业务唯一键批量加载已存在行，构建 ``key 元组 -> 实例`` 映射。

        Args:
            rows: 已剔除 None 的数据行列表。
            unique_keys: 业务唯一键字段名列表。

        Returns:
            以唯一键值元组为键的已存在实例字典；无可定位行时返回空字典。
        """
        keys = {tuple(data[k] for k in unique_keys) for data in rows if all(k in data and data[k] is not None for k in unique_keys)}
        if not keys:
            return {}

        result: dict[tuple[Any, ...], M] = {}
        if len(unique_keys) == 1:
            col = getattr(self.model, unique_keys[0])
            values = [key[0] for key in keys]
            for chunk in _chunked(values, _IN_QUERY_CHUNK):
                stmt = select(self.model).where(col.in_(chunk))
                for inst in self.session.execute(stmt).scalars().all():
                    result[(getattr(inst, unique_keys[0]),)] = inst
            return result

        cols = [getattr(self.model, k) for k in unique_keys]
        for chunk in _chunked(list(keys), _IN_QUERY_CHUNK):
            stmt = select(self.model).where(tuple_(*cols).in_(chunk))
            for inst in self.session.execute(stmt).scalars().all():
                result[tuple(getattr(inst, k) for k in unique_keys)] = inst
        return result
