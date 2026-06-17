"""共性问题公示表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


class CDEProblem(BaseModel):
    """共性问题公示表"""

    __tablename__ = "cde_problem"
    __table_args__ = (
        Index("idx_cde_problem_problem_type", "problem_type"),
        Index("idx_cde_problem_publish_time", "publish_time"),
        Index("uq_cde_problem_id_code", "id_code", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    id_code = Column(String, comment="条目编码")
    problem_type = Column(String, comment="类型")
    answer_content = Column(Text, comment="回答内容")
    problem_content = Column(Text, comment="问题内容")
    publish_time = Column(String, comment="公示时间")
