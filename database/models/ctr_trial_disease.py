"""ChiCTR 目标疾病表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Index, Integer, String

from sqlalchemy.orm import Mapped, mapped_column
from database import BaseModel


class CTRTrialDisease(BaseModel):
    """ChiCTR 目标疾病表"""

    __tablename__ = "ctr_trial_disease"
    __table_args__ = (
        Index("idx_ctr_trial_disease_registration_number", "registration_number"),
        Index(
            "idx_ctr_trial_disease_unique",
            "registration_number",
            "target_disease",
            unique=True))

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str] = mapped_column(String, nullable=False, comment="注册号")
    target_disease: Mapped[str | None] = mapped_column(String, comment="目标疾病(中文)")
    target_disease_en: Mapped[str | None] = mapped_column(String, comment="目标疾病(英文)")
    target_disease_code: Mapped[str | None] = mapped_column(String, comment="目标疾病代码(中文)")
    target_disease_code_en: Mapped[str | None] = mapped_column(String, comment="目标疾病代码(英文)")
    is_update: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="是否已更新")
    delete_status: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="删除状态")
