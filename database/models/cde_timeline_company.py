"""企业时间线表

跨 CDE 各业务表，按企业维度汇总所有业务事件的时间线。
一条源记录若包含多个企业（以 ``;`` 分隔），
会拆分为多条时间线记录，company_name 存单个企业名，
raw_company_name 保留原始值便于回溯。 ORM 模型."""

from __future__ import annotations

from datetime import date

from database.types import FlexibleDate

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel


class CDETimelineCompany(BaseModel):
    """企业时间线表

    跨 CDE 各业务表，按企业维度汇总所有业务事件的时间线。
    一条源记录若包含多个企业（以 ``;`` 分隔），
    会拆分为多条时间线记录，company_name 存单个企业名，
    raw_company_name 保留原始值便于回溯。
    """

    __tablename__ = "cde_timeline_company"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    company_name: Mapped[str | None] = mapped_column(String, comment="企业名称（已拆分，单条记录只含一个企业）")
    company_clean_name: Mapped[str | None] = mapped_column(String, comment="企业清洗名称")
    raw_company_name: Mapped[str | None] = mapped_column(String, comment="原始企业名称（来源表中的原始字段值，可能含多个企业）")
    company_role: Mapped[str | None] = mapped_column(String, comment="企业角色：申请企业/注册申请人/申请单位/申请人/上市许可持有人/生产企业/企业")
    event_type: Mapped[str | None] = mapped_column(
        String, comment="事件类型：受理/审评进度/沟通交流/优先审评/突破性治疗/附条件批准/默示许可/上市药品/原料药登记/药用辅料登记/药包材登记/上市化学药品"
    )
    event_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="事件日期")
    drug_name: Mapped[str | None] = mapped_column(String, comment="关联品种名称")
    drug_clean_name: Mapped[str | None] = mapped_column(String, comment="药品清洗名称")
    accept_id: Mapped[str | None] = mapped_column(String, comment="关联受理号")
    source_table: Mapped[str | None] = mapped_column(String, comment="数据来源表名")
    source_id: Mapped[int | None] = mapped_column(Integer, comment="来源表主键 ID")
