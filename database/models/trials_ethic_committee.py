"""标准伦理委员会表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


class TrialEthicCommittee(BaseModel):
    """标准伦理委员会表"""

    __tablename__ = "trials_ethic_committee"
    __table_args__ = (
        Index("idx_trials_ethic_committee_clean_name", "clean_name"),
        Index("idx_trials_ethic_committee_manual_id", "is_manual", "id"),
        Index(
            "uq_trials_ethic_committee_name_clean_name",
            "name",
            "clean_name",
            unique=True,
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    name = Column(String, nullable=False, comment="伦理委员会名称")
    clean_name = Column(String, comment="清洗后名称")
    aliases = Column(Text, comment="别名列表")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    address = Column(String, comment="地址")
    contacts = Column(Text, comment="联系人JSON数组")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")
    source = Column(String, comment="数据来源")
    registration_time = Column(String, comment="登记时间")
