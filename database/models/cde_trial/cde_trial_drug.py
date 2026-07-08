"""试验药物明细表（与 cde_trials 主表一对多） ORM 模型."""

from __future__ import annotations

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel


class CDETrialDrug(BaseModel):
    """试验药物明细表（与 cde_trials 主表一对多）"""

    __tablename__ = "cde_trial_drug"
    __table_args__ = (Index("idx_cde_trial_drug_drug_name", "drug_name"), Index("idx_cde_trial_drug_registration_number", "registration_number"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str] = mapped_column(String, nullable=False, comment="登记号")
    drug_name: Mapped[str | None] = mapped_column(String, comment="药物名称")
    drug_clean_name: Mapped[str | None] = mapped_column(String, comment="药品清洗名称")
    drug_type: Mapped[str | None] = mapped_column(String, comment="药物类型")
    indication: Mapped[str | None] = mapped_column(String, comment="适应症")
    generic_name_cn: Mapped[str | None] = mapped_column(String, comment="中文通用名")
    generic_name_en: Mapped[str | None] = mapped_column(String, comment="英文通用名")
    product_name: Mapped[str | None] = mapped_column(String, comment="商品名称")
    dosage_form: Mapped[str | None] = mapped_column(String, comment="剂型")
    specification: Mapped[str | None] = mapped_column(String, comment="规格")
    dosage_usage: Mapped[str | None] = mapped_column(String, comment="用法用量")
    treatment_duration: Mapped[str | None] = mapped_column(String, comment="用药时程")
