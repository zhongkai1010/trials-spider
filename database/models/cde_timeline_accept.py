"""受理号时间线表

基于 accept_id / acceptid_code 聚合 CDE 各业务表的事件，
按时间排序形成单一受理号的完整审评审批时间线。

数据来源覆盖：
- cde_accept（受理品种）
- cde_accept_review（审评进度）
- cde_review_new（新报品种公示）
- cde_review_supplement（补充申请公示）
- cde_review_direct（直接审批公示）
- cde_priority（优先审评）
- cde_breakthrough（突破性治疗）
- cde_default（临床试验默示许可）
- cde_market_drug（上市药品目录） ORM 模型."""

from __future__ import annotations

from datetime import date

from database.types import FlexibleDate

from sqlalchemy import Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel


class CDETimelineAccept(BaseModel):
    """受理号时间线表

    基于 accept_id / acceptid_code 聚合 CDE 各业务表的事件，
    按时间排序形成单一受理号的完整审评审批时间线。

    数据来源覆盖：
    - cde_accept（受理品种）
    - cde_accept_review（审评进度）
    - cde_review_new（新报品种公示）
    - cde_review_supplement（补充申请公示）
    - cde_review_direct（直接审批公示）
    - cde_priority（优先审评）
    - cde_breakthrough（突破性治疗）
    - cde_default（临床试验默示许可）
    - cde_market_drug（上市药品目录）
    """

    __tablename__ = "cde_timeline_accept"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id: Mapped[str | None] = mapped_column(String, comment="受理号")
    acceptid_code: Mapped[str | None] = mapped_column(String, comment="CDE 受理侧编码")
    drug_name: Mapped[str | None] = mapped_column(String, comment="药品名称")
    drug_clean_name: Mapped[str | None] = mapped_column(String, comment="药品清洗名称")
    drug_type: Mapped[str | None] = mapped_column(String, comment="药品类型（中药/化药/生物制品）")
    company_name: Mapped[str | None] = mapped_column(String, comment="企业名称（申请单位/注册申请人）")
    company_clean_name: Mapped[str | None] = mapped_column(String, comment="企业清洗名称")
    event_type: Mapped[str | None] = mapped_column(String, comment="事件类型：受理/审评进度/新报公示/补充申请/直接审批/优先审评/突破性治疗/默示许可/上市药品")
    event_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="事件日期")
    event_status: Mapped[str | None] = mapped_column(String, comment="事件状态/结论（如审评状态、公示类型等）")
    source_table: Mapped[str | None] = mapped_column(String, comment="数据来源表名")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注/补充信息（如适应症、审评理由等）")
    sort_order: Mapped[int | None] = mapped_column(Integer, default=0, comment="排序序号")
