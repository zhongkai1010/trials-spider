"""新报品种公示表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

from database import BaseModel


class CDEReviewNew(BaseModel):
    """新报品种公示表"""

    __tablename__ = "cde_review_new"
    __table_args__ = (
        Index("idx_cde_review_new_category", "category"),
        Index("idx_cde_review_new_center_entry_time", "center_entry_time"),
        Index("idx_cde_review_new_drug_name", "drug_name"),
        Index("idx_cde_review_new_publicity_type", "publicity_type"),
        Index("idx_cde_review_new_review_status", "review_status"),
        Index("idx_cde_review_new_review_task_class", "review_task_class"),
        Index("uq_cde_review_new_accept_id", "accept_id", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id = Column(String, comment="受理号")
    acceptid_code = Column(String, comment="CDE 受理侧编码")
    company_name = Column(String, comment="企业名称")
    acceptance_date = Column(String, comment="承办日期")
    drug_name = Column(String, comment="药品名称")
    drug_type = Column(String, comment="药品类型")
    center_entry_time = Column(String, comment="进入中心时间")
    review_status = Column(String, comment="审评状态")
    pharmacology_toxicology = Column(String, comment="药理毒理")
    clinical = Column(String, comment="临床")
    pharmacy = Column(String, comment="药学")
    statistics = Column(String, comment="统计")
    clinical_pharmacology = Column(String, comment="临床药理")
    compliance = Column(String, comment="合规")
    remark = Column(String, comment="备注")
    publicity_type = Column(String, comment="公示类型")
    review_task_class = Column(String, comment="审评任务分类")
    category = Column(String, comment="类别")
