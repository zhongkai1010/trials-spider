"""试验药物明细表（与 cde_trials 主表一对多） ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

from database import BaseModel


class CDETrialDrug(BaseModel):
    """试验药物明细表（与 cde_trials 主表一对多）"""

    __tablename__ = "cde_trial_drug"
    __table_args__ = (
        Index("idx_cde_trial_drug_drug_name", "drug_name"),
        Index("idx_cde_trial_drug_registration_number", "registration_number"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="登记号")
    drug_name = Column(String, comment="药物名称")
    drug_type = Column(String, comment="药物类型")
    indication = Column(String, comment="适应症")
    generic_name_cn = Column(String, comment="中文通用名")
    generic_name_en = Column(String, comment="英文通用名")
    product_name = Column(String, comment="商品名称")
    dosage_form = Column(String, comment="剂型")
    specification = Column(String, comment="规格")
    dosage_usage = Column(String, comment="用法用量")
    treatment_duration = Column(String, comment="用药时程")
