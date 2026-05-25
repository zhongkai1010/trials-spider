"""Repository 基类 — 通用 CRUD 操作。

所有具体 Repository 继承此类，自动获得 ``get_by_id``、``count_all``、``list_all``、``delete``

等方法，并可覆写或新增表专属查询。

"""

from __future__ import annotations

from typing import Any, Dict, Generic, List, Optional, Sequence, Tuple, Type, TypeVar

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from databse.base import BaseModel

M = TypeVar("M", bound="BaseModel")


class BaseRepository(Generic[M]):
    """泛型 Repository 基类。

    用法：

        class CdeTrialRepository(BaseRepository[CdeTrial]):

            model = CdeTrial

            def find_by_status(self, status: str) -> list[CdeTrial]: ...

    """

    model: Type[M]

    """子类必须指定此属性为对应的 Model 类。"""

    def __init__(self, session: Session) -> None:
        self.session = session

    # ── 基础查询 ──

    def get_by_id(self, obj_id: int) -> Optional[M]:
        """按主键 ID 查询单条记录。

        Args:
            obj_id: 主键值。

        Returns:
            模型实例，不存在时返回 ``None``。
        """
        return self.session.get(self.model, obj_id)

    def get_or_none(self, **filters: Any) -> Optional[M]:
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

    def list_all(self, offset: int = 0, limit: int = 100, order_by: Optional[str] = "id") -> List[M]:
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

    def list_by(self, offset: int = 0, limit: int = 100, **filters: Any) -> List[M]:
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

    def create(self, **kwargs: Any) -> M:
        """创建一条新记录并提交。

        Args:
            **kwargs: 模型字段名=值的键值对。

        Returns:
            已持久化的模型实例（含自增 ID）。
        """
        instance = self.model(**kwargs)

        self.session.add(instance)

        self.session.commit()

        return instance

    def create_batch(self, instances: Sequence[M]) -> List[M]:
        """批量创建记录并提交。

        Args:
            instances: 模型实例的可迭代序列。

        Returns:
            已持久化的模型实例列表。
        """
        self.session.add_all(instances)

        self.session.commit()

        return list(instances)

    def update(self, instance: M, **kwargs: Any) -> M:
        """更新已存在记录的指定字段并提交。

        Args:
            instance: 需更新的模型实例（必须已持久化）。
            **kwargs: 要更新的字段名=新值。

        Returns:
            更新后的模型实例。
        """
        for k, v in kwargs.items():
            setattr(instance, k, v)

        self.session.commit()

        return instance

    def delete(self, instance: M) -> None:
        """删除一条记录并提交。

        Args:
            instance: 需删除的模型实例（必须已持久化）。
        """
        self.session.delete(instance)
        self.session.commit()

    def delete_by_id(self, obj_id: int) -> bool:
        """按主键 ID 删除记录并提交。

        Args:
            obj_id: 主键值。

        Returns:
            删除成功返回 ``True``，ID 不存在返回 ``False``。
        """
        instance = self.get_by_id(obj_id)

        if instance is None:
            return False

        self.session.delete(instance)
        self.session.commit()

        return True

    # ── 批量 upsert ──

    def upsert(self, model_instance: M) -> M:
        """按主键插入或更新一条记录（``session.merge``）。

        注意：``merge`` 仅按**主键**匹配。若业务唯一键不是主键，
        应使用 ``batch_upsert`` 方法。

        Args:
            model_instance: 待持久化的模型实例（含主键）。

        Returns:
            合并后的模型实例。
        """
        merged = self.session.merge(model_instance)

        self.session.commit()

        return merged

    # ── 批量 upsert（按业务唯一键） ──

    def batch_upsert(
        self,
        data_list: List[Optional[Dict[str, Any]]],
        unique_keys: List[str],
        *,
        commit: bool = True,
    ) -> Tuple[int, int]:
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
        written, skipped = 0, 0
        for data in data_list:
            if data is None:
                skipped += 1
                continue
            filters = {k: data[k] for k in unique_keys if k in data}
            existing = self.get_or_none(**filters)
            if existing:
                for k, v in data.items():
                    setattr(existing, k, v)
            else:
                instance = self.model(**data)
                self.session.add(instance)
                if not commit:
                    self.session.flush()
            written += 1
        if commit:
            self.session.commit()
        return written, skipped
