"""trials-spider model file"""

from __future__ import annotations

from sqlalchemy import Column, DateTime, Integer, String, Text, func

from databse.base import BaseModel


class TrialDrugName(BaseModel):
    """药品名称汇总表"""

    __tablename__ = "trials_drug_name"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, comment="药品名称")
    clean_name = Column(String, comment="清洗后名称")
    drug_type = Column(String, comment="药品类型（中药/化药/生物制品）")
    dosage_form = Column(String, comment="剂型")
    specification = Column(String, comment="规格")
    category = Column(String, comment="语言分类（cn_pure/eng_pure/cn_eng_mixed）")
    source = Column(String, comment="来源（cde/cde_trial）")
    third_party_id = Column(String, comment="第三方ID")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")
    updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")

    __table_args__ = (
        # UNIQUE(name, third_party_id, source)
    )


class TrialStandardDrug(BaseModel):
    """标准药品表"""

    __tablename__ = "trials_standard_drug"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, comment="药品名称")
    clean_name = Column(String, comment="清洗后名称")
    aliases = Column(Text, comment="别名列表")
    drug_type = Column(String, comment="药品类型（中药/化药/生物制品）")
    dosage_form = Column(String, comment="剂型")
    specification = Column(String, comment="规格")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")
    updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")

    __table_args__ = (
        # UNIQUE(name, clean_name)
    )
