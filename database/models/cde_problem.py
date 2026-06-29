"""共性问题公示表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CDEProblem(BaseModel):
    """共性问题公示表"""

    __tablename__ = "cde_problem"
    __table_args__ = (
        Index("idx_cde_problem_problem_type", "problem_type"),
        Index("idx_cde_problem_publish_time", "publish_time"),
        Index("uq_cde_problem_id_code", "id_code", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    id_code: Mapped[str | None] = mapped_column(String, comment="条目编码")
    problem_type: Mapped[str | None] = mapped_column(String, comment="类型")
    answer_content: Mapped[str | None] = mapped_column(Text, comment="回答内容")
    problem_content: Mapped[str | None] = mapped_column(Text, comment="问题内容")
    publish_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="公示时间")
