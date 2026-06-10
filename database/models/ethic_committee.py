"""trials-spider model file"""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


class TrialEthicCommitteeApproval(BaseModel):
    """伦理委员会审批汇总表"""

    __tablename__ = "trials_ethic_committee_approval"
    __table_args__ = (
        Index("idx_trials_ethic_committee_approval_name", "name"),
        Index("idx_trials_ethic_committee_approval_category_manual_id", "category", "is_manual", "id"),
        Index("idx_trials_ethic_committee_approval_manual_id", "is_manual", "id"),
        Index("idx_trials_ethic_committee_approval_manual_clean_name", "is_manual", "clean_name"),
        Index(
            "uq_trials_ethic_committee_approval_name_third_party_id_source",
            "name",
            "third_party_id",
            "source",
            unique=True,
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    name = Column(String, nullable=False, comment="伦理委员会名称")
    clean_name = Column(String, comment="清洗后名称")
    approval_date = Column(String, comment="批准日期")
    review_conclusion = Column(String, comment="审查结论")
    approval_number = Column(String, comment="批件号")
    contact_name = Column(String, comment="联系人")
    contact_phone = Column(String, comment="联系电话")
    contact_email = Column(String, comment="联系邮箱")
    contact_address = Column(String, comment="联系地址")
    category = Column(String, comment="语言分类（cn_pure/eng_pure/cn_eng_mixed）")
    source = Column(String, comment="来源（cde_trial/ctr_trial）")
    third_party_id = Column(String, comment="第三方ID（关联试验登记号）")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")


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
