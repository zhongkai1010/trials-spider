"""标准机构表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


class TrialInstitution(BaseModel):
    """标准机构表"""

    __tablename__ = "trials_institution"
    __table_args__ = (
        Index("idx_trials_institution_clean_name", "clean_name"),
        Index(
            "idx_trials_institution_project_clean_name_unique",
            "name",
            "clean_name",
            unique=True,
        ),
        Index("idx_trials_institution_region", "country", "province", "city", "district"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    name = Column(String, nullable=False, comment="机构名称")
    clean_name = Column(String, comment="清洗后名称")
    aliases = Column(Text, comment="别名列表")
    country = Column(String, comment="国家")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    address = Column(String, comment="地址")
    registration_time = Column(String, comment="登记时间")
    source = Column(String, comment="数据来源")
    registration_status = Column(String, comment="登记状态")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")
