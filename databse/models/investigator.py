"""trials-spider model file"""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from databse import BaseModel


class TrialInvestigatorName(BaseModel):
    """研究者名称汇总表"""

    __tablename__ = "trials_investigator_name"
    __table_args__ = (
        Index("idx_tin_clean_name", "clean_name"),
        Index("idx_tin_institution_clean_name", "institution_clean_name"),
        Index("idx_tin_institution_name", "institution_name"),
        Index("idx_tin_is_manual", "is_manual"),
        Index("idx_tin_is_sync", "is_sync"),
        Index("idx_tin_name", "name"),
        Index(
            "uq_tin_name_institution_source_third_party_id",
            "name",
            "institution_name",
            "source",
            "third_party_id",
            unique=True,
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, comment="研究者姓名")
    clean_name = Column(String, comment="清洗后姓名")
    institution_name = Column(String, comment="机构名称")
    institution_clean_name = Column(String, comment="清洗后机构名称")
    degree = Column(String, comment="学位")
    title = Column(String, comment="职称")
    phone = Column(String, comment="电话")
    email = Column(String, comment="邮箱")
    specialty_name = Column(String, comment="专业名称")
    category = Column(String, comment="语言分类（cn_pure/eng_pure/cn_eng_mixed）")
    source = Column(String, comment="来源（cde_trial/ctr_trial）")
    third_party_id = Column(String, comment="第三方ID")
    country = Column(String, comment="国家")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    address = Column(String, comment="详细地址")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")


class TrialStandardInvestigator(BaseModel):
    """标准研究者表"""

    __tablename__ = "trials_standard_investigator"
    __table_args__ = (
        Index("idx_tsi_institution_clean_name", "institution_clean_name"),
        Index("idx_tsi_institution_name", "institution_name"),
        Index("idx_tsi_inv_clean_name", "clean_name"),
        Index("idx_tsi_is_manual", "is_manual"),
        Index("idx_tsi_is_sync", "is_sync"),
        Index("idx_tsi_name", "name"),
        Index("uq_tsi_name_institution_name", "name", "institution_name", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, comment="研究者姓名")
    clean_name = Column(String, comment="清洗后姓名")
    institution_name = Column(String, comment="机构名称")
    institution_clean_name = Column(String, comment="清洗后机构名称")
    degree = Column(String, comment="学位")
    title = Column(String, comment="职称")
    phone = Column(String, comment="电话")
    email = Column(String, comment="邮箱")
    specialty_name = Column(String, comment="专业名称")
    aliases = Column(Text, comment="别名列表")
    country = Column(String, comment="国家")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    address = Column(String, comment="详细地址")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")
