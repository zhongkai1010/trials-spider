"""补充申请公示表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

from database import BaseModel


class CDEReviewSupplement(BaseModel):
    """补充申请公示表"""

    __tablename__ = "cde_review_supplement"
    __table_args__ = (
        Index("idx_cde_review_supplement_clinical", "clinical"),
        Index("idx_cde_review_supplement_clinical_pharmacology", "clinical_pharmacology"),
        Index("idx_cde_review_supplement_compliance", "compliance"),
        Index("idx_cde_review_supplement_created_at", "created_at"),
        Index("idx_cde_review_supplement_drug_name", "drug_name"),
        Index("idx_cde_review_supplement_pharmacology_toxicology", "pharmacology_toxicology"),
        Index("idx_cde_review_supplement_pharmacy", "pharmacy"),
        Index("idx_cde_review_supplement_publicity_type", "publicity_type"),
        Index("idx_cde_review_supplement_remark", "remark"),
        Index("idx_cde_review_supplement_review_branch", "review_branch"),
        Index("idx_cde_review_supplement_review_department", "review_department"),
        Index("idx_cde_review_supplement_review_status", "review_status"),
        Index("idx_cde_review_supplement_statistics", "statistics"),
        Index("idx_cde_review_supplement_task_start_time", "task_start_time"),
        Index("idx_cde_review_supplement_type", "type"),
        Index("idx_cde_review_supplement_updated_at", "updated_at"),
        Index("uq_cde_review_supplement_accept_id", "accept_id", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id = Column(String, comment="受理号")
    acceptid_code = Column(String, comment="CDE 受理侧编码")
    company_name = Column(String, comment="企业名称")
    acceptance_date = Column(String, comment="承办日期")
    drug_name = Column(String, comment="药品名称")
    drug_type = Column(String, comment="药品类型")
    task_start_time = Column(String, comment="任务启动时间")
    review_status = Column(String, comment="审评状态")
    pharmacology_toxicology = Column(String, comment="药理毒理")
    clinical = Column(String, comment="临床")
    pharmacy = Column(String, comment="药学")
    statistics = Column(String, comment="统计")
    clinical_pharmacology = Column(String, comment="临床药理")
    compliance = Column(String, comment="合规")
    remark = Column(String, comment="备注")
    publicity_type = Column(String, comment="公示类型")
    review_department = Column(String, comment="审评部")
    review_branch = Column(String, comment="综合/专业")
    type = Column(String, comment="类型")
