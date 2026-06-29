"""伦理委员会审批汇总表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class TrialEthicCommitteeApproval(BaseModel):
    """伦理委员会审批汇总表"""

    __tablename__ = "trials_ethic_committee_approval"
    __table_args__ = (
        Index("idx_trials_ethic_committee_approval_name", "name"),
        Index("idx_trials_ethic_committee_approval_category_manual_id", "category", "is_manual", "id"),
        Index("idx_trials_ethic_committee_approval_manual_id", "is_manual", "id"),
        Index("idx_trials_ethic_committee_approval_manual_clean_name", "is_manual", "clean_name"),
        Index("uq_trials_ethic_committee_approval_name_third_party_id_source", "name", "third_party_id", "source", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    name: Mapped[str] = mapped_column(String, nullable=False, comment="伦理委员会名称")
    clean_name: Mapped[str | None] = mapped_column(String, comment="清洗后名称")
    approval_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="批准日期")
    review_conclusion: Mapped[str | None] = mapped_column(String, comment="审查结论")
    approval_number: Mapped[str | None] = mapped_column(String, comment="批件号")
    contact_name: Mapped[str | None] = mapped_column(String, comment="联系人")
    contact_phone: Mapped[str | None] = mapped_column(String, comment="联系电话")
    contact_email: Mapped[str | None] = mapped_column(String, comment="联系邮箱")
    contact_address: Mapped[str | None] = mapped_column(String, comment="联系地址")
    category: Mapped[str | None] = mapped_column(String, comment="语言分类（cn_pure/eng_pure/cn_eng_mixed）")
    source: Mapped[str | None] = mapped_column(String, comment="来源（cde_trial/ctr_trial）")
    third_party_id: Mapped[str | None] = mapped_column(String, comment="第三方ID（关联试验登记号）")
    is_manual: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="是否手动录入")
    registration_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="登记时间")
