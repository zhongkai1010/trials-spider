"""trials-spider model file"""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from databse import BaseModel


class TrialDrugName(BaseModel):
    """药品名称汇总表"""

    __tablename__ = "trials_drug_name"
    __table_args__ = (
        Index("idx_trial_drug_name_name", "name"),
        Index("idx_trial_drug_name_is_sync", "is_sync"),
        Index("uq_trial_drug_name_name_third_party_id_source", "name", "third_party_id", "source", unique=True),
    )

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


class TrialStandardDrug(BaseModel):
    """标准药品表"""

    __tablename__ = "trials_standard_drug"
    __table_args__ = (
        Index("idx_trial_standard_drug_clean_name", "clean_name"),
        Index("idx_trial_standard_drug_is_sync", "is_sync"),
        Index("uq_trial_standard_drug_name_clean_name", "name", "clean_name", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, comment="药品名称")
    clean_name = Column(String, comment="清洗后名称")
    aliases = Column(Text, comment="别名列表")
    drug_type = Column(String, comment="药品类型（中药/化药/生物制品）")
    dosage_form = Column(String, comment="剂型")
    specification = Column(String, comment="规格")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")
