"""trials-spider model file"""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


class TrialDrugName(BaseModel):
    """药品名称汇总表"""

    __tablename__ = "trials_drug_name"
    __table_args__ = (
        Index("idx_trials_drug_name_name", "name"),
        Index(
            "uq_trials_drug_name_name_third_party_id_source_company_name",
            "name",
            "third_party_id",
            "source",
            "company_name",
            unique=True,
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    name = Column(String, nullable=False, comment="药品名称")
    clean_name = Column(String, comment="清洗后名称")
    drug_type = Column(String, comment="药品类型（中药/化药/生物制品）")
    dosage_form = Column(String, comment="剂型")
    specification = Column(String, comment="规格")
    registration_class = Column(String, comment="注册分类")
    company_name = Column(String, comment="企业名称（申请单位/注册申请人/上市许可持有人等）")
    company_clean_name = Column(String, comment="企业清洗后名称")
    category = Column(String, comment="语言分类（cn_pure/eng_pure/cn_eng_mixed）")
    event_date = Column(String, comment="事件日期")
    event_summary = Column(Text, comment="事件摘要")
    source = Column(String, comment="来源（cde/cde_trial）")
    third_party_id = Column(String, comment="第三方ID")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")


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
