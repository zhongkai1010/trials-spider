"""Repository 基类 — 通用 CRUD 操作。

所有具体 Repository 继承此类，自动获得 ``get_by_id``、``count_all``、``list_all``、``delete``

等方法，并可覆写或新增表专属查询。

"""

from __future__ import annotations

from typing import Any, Dict, Generic, List, Optional, Sequence, Tuple, Type, TypeVar

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from databse.base import Base

M = TypeVar("M", bound="Base")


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
        return self.session.get(self.model, obj_id)

    def get_or_none(self, **filters: Any) -> Optional[M]:
        stmt = select(self.model).filter_by(**filters).limit(1)

        return self.session.execute(stmt).scalar_one_or_none()

    def exists(self, **filters: Any) -> bool:
        stmt = select(self.model).filter_by(**filters)

        return self.session.execute(stmt).first() is not None

    def count_all(self) -> int:
        stmt = select(func.count()).select_from(self.model)

        return self.session.execute(stmt).scalar() or 0

    def count(self, **filters: Any) -> int:
        stmt = select(func.count()).select_from(self.model).filter_by(**filters)

        return self.session.execute(stmt).scalar() or 0

    def list_all(self, offset: int = 0, limit: int = 100, order_by: Optional[str] = "id") -> List[M]:
        stmt = select(self.model).offset(offset).limit(limit)

        if order_by:
            col = getattr(self.model, order_by, None)

            if col is not None:
                stmt = stmt.order_by(col)

        return list(self.session.execute(stmt).scalars().all())

    def list_by(self, offset: int = 0, limit: int = 100, **filters: Any) -> List[M]:
        stmt = select(self.model).filter_by(**filters).offset(offset).limit(limit)

        return list(self.session.execute(stmt).scalars().all())

    # ── 写入操作 ──

    def create(self, **kwargs: Any) -> M:
        instance = self.model(**kwargs)

        self.session.add(instance)

        self.session.commit()

        return instance

    def create_batch(self, instances: Sequence[M]) -> List[M]:
        self.session.add_all(instances)

        self.session.commit()

        return list(instances)

    def update(self, instance: M, **kwargs: Any) -> M:
        for k, v in kwargs.items():
            setattr(instance, k, v)

        self.session.commit()

        return instance

    def delete(self, instance: M) -> None:
        self.session.delete(instance)
        self.session.commit()

    def delete_by_id(self, obj_id: int) -> bool:
        instance = self.get_by_id(obj_id)

        if instance is None:
            return False

        self.session.delete(instance)
        self.session.commit()

        return True

    # ── 批量 upsert ──

    def upsert(self, model_instance: M) -> M:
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
            written += 1
        if commit:
            self.session.commit()
        return written, skipped
