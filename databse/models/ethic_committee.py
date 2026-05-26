"""trials-spider model file"""

from __future__ import annotations

from sqlalchemy import Column, DateTime, Integer, String, Text, func

from databse.base import BaseModel


class TrialEthicCommitteeApproval(BaseModel):
    """伦理委员会审批汇总表"""

    __tablename__ = "trials_ethic_committee_approval"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, comment="伦理委员会名称")
    clean_name = Column(String, comment="清洗后名称")
    registration_number = Column(String, comment="关联试验登记号")
    approval_date = Column(String, comment="批准日期")
    review_conclusion = Column(String, comment="审查结论")
    approval_number = Column(String, comment="批件号")
    contact_name = Column(String, comment="联系人")
    contact_phone = Column(String, comment="联系电话")
    contact_email = Column(String, comment="联系邮箱")
    contact_address = Column(String, comment="联系地址")
    category = Column(String, comment="语言分类（cn_pure/eng_pure/cn_eng_mixed）")
    source = Column(String, comment="来源（cde_trial/ctr_trial）")
    third_party_id = Column(String, comment="第三方ID")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")
    updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")

    __table_args__ = (
        # UNIQUE(name, registration_number, source)
    )


class TrialStandardEthicCommittee(BaseModel):
    """标准伦理委员会表"""

    __tablename__ = "trials_standard_ethic_committee"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, comment="伦理委员会名称")
    clean_name = Column(String, comment="清洗后名称")
    aliases = Column(Text, comment="别名列表")
    contact_name = Column(String, comment="联系人")
    contact_phone = Column(String, comment="联系电话")
    contact_email = Column(String, comment="联系邮箱")
    contact_address = Column(String, comment="联系地址")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")
    updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")

    __table_args__ = (
        # UNIQUE(name, clean_name)
    )
