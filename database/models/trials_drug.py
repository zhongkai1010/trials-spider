"""标准药品表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


class TrialDrug(BaseModel):
    """标准药品表"""

    __tablename__ = "trials_drug"
    __table_args__ = (
        Index("idx_trials_drug_clean_name", "clean_name"),
        Index(
            "uq_trials_drug_name_clean_name",
            "name",
            "clean_name",
            unique=True,
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    name = Column(String, nullable=False, comment="药品名称")
    clean_name = Column(String, comment="清洗后名称")
    aliases = Column(Text, comment="别名列表")
    drug_type = Column(String, comment="药品类型（中药/化药/生物制品）")
    dosage_form = Column(String, comment="剂型")
    specification = Column(String, comment="规格")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")
    source = Column(String, comment="数据来源")
    registration_time = Column(String, comment="登记时间")
