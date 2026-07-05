"""cfdi_investigator -- Repository

CFDI 研究者表 CRUD, 查询

迁移自 ``apps/cfdi/database/cfdi_investigator.py``

"""

from typing import Any, Optional

from sqlalchemy import func

from database.models import CFDIInstitution, CFDIInvestigator
from database.repositories.base import BaseRepository


class CFDIInvestigatorRepository(BaseRepository[CFDIInvestigator]):
    model = CFDIInvestigator

    def list_by_registration_number(self, reg: str) -> list[CFDIInvestigator]:
        """按注册号查询研究者列表。"""
        return self.list_by(registration_number=reg, limit=-1)

    def upsert_batch(
        self,
        registration_number: str,
        institution_name: str,
        investigators_data: list[dict[str, str]],
    ) -> int:
        """插入或更新研究者明细数据.

        Args:
            registration_number: 备案号
            institution_name: 机构名称
            investigators_data: 研究者数据列表每项含 专业名称/主要研究者/职称/专业备案时间

        Returns:
            插入/更新的记录数
        """
        count = 0
        current_keys: set[tuple[str, str]] = set()

        for item in investigators_data:
            specialty_name = (item.get("专业名称") or "").strip()
            principal_investigator = (item.get("主要研究者") or "").strip()

            if not specialty_name or not principal_investigator:
                continue
            current_keys.add((specialty_name, principal_investigator))
            data = dict(
                registration_number=registration_number,
                institution_name=institution_name,
                specialty_name=specialty_name,
                principal_investigator=principal_investigator,
                title=(item.get("职称") or "").strip(),
                registration_time=(item.get("专业备案时间") or "").strip(),
                is_cancelled=0,
            )
            w, _ = self.batch_upsert(
                [data],
                unique_keys=["registration_number", "specialty_name", "principal_investigator"],
            )
            count += w

        self._mark_missing_investigators_cancelled(registration_number, current_keys)
        return count

    def _mark_missing_investigators_cancelled(
        self,
        registration_number: str,
        current_keys: set[tuple[str, str]],
    ) -> int:
        """将当前 JSON 中已不存在的历史研究者明细标记为注销。

        Args:
            registration_number: 当前机构备案号。
            current_keys: 本次 JSON 有效的 ``(专业名称, 主要研究者)`` 集合。

        Returns:
            本次标记为注销的旧记录数量。
        """
        cancelled_count = 0
        rows = self.list_by_registration_number(registration_number)
        for row in rows:
            key = (row.specialty_name, row.principal_investigator)
            if key in current_keys:
                continue
            if row.is_cancelled == 1:
                continue
            row.is_cancelled = 1
            cancelled_count += 1
        if cancelled_count:
            self.session.commit()
        return cancelled_count

    def list_institutions_with_investigators(self) -> list[tuple[str, str, str]]:
        """查询含研究者 JSON 且已解析的机构记录."""
        rows = (
            self.session.query(CFDIInstitution)
            .filter(
                CFDIInstitution.registered_specialty_and_principal_investigator.isnot(None),
                CFDIInstitution.registered_specialty_and_principal_investigator != "",
                CFDIInstitution.is_parsed == 1,
            )
            .all()
        )
        return [
            (
                (r.registration_number or ""),
                (r.institution_name or ""),
                (r.registered_specialty_and_principal_investigator or ""),
            )
            for r in rows
        ]

    def sync_from_json(
        self,
        registration_number: str,
        institution_name: str,
        json_data: Optional[str],
    ) -> int:
        """从 JSON 字符串同步研究者数据."""
        if not json_data or not json_data.strip():
            return 0

        import json

        try:
            investigators_list = json.loads(json_data)

            if not isinstance(investigators_list, list):
                return 0

            return self.upsert_batch(registration_number, institution_name, investigators_list)

        except (json.JSONDecodeError, ValueError) as e:
            raise ValueError(f"解析研究者 JSON 数据失败: {e}") from e

    def fetch_group_sample(self, *, limit: int = 5) -> list[dict[str, Any]]:
        """读取分组样例（按机构+主要研究者分组）."""

        rows = (
            self.session.query(
                self.model.institution_name,
                self.model.principal_investigator,
                func.count().label("total"),
            )
            .filter(
                func.trim(func.coalesce(self.model.institution_name, "")) != "",
                func.trim(func.coalesce(self.model.principal_investigator, "")) != "",
            )
            .group_by(self.model.institution_name, self.model.principal_investigator)
            .order_by(func.count().desc())
            .limit(max(1, limit))
            .all()
        )
        return [
            {
                "institution_name": (r[0] or ""),
                "principal_investigator": (r[1] or ""),
                "total": int(r[2] or 0),
            }
            for r in rows
        ]

    def count_groups(self) -> int:
        """统计有效分组数量."""

        subq = (
            self.session.query(self.model.institution_name, self.model.principal_investigator)
            .filter(
                func.trim(func.coalesce(self.model.institution_name, "")) != "",
                func.trim(func.coalesce(self.model.principal_investigator, "")) != "",
            )
            .group_by(self.model.institution_name, self.model.principal_investigator)
            .subquery()
        )
        return self.session.query(func.count()).select_from(subq).scalar() or 0

    def fetch_groups_range(self, offset: int, limit: int) -> list[dict[str, Any]]:
        """分页读取分组数据."""

        rows = (
            self.session.query(
                self.model.institution_name,
                self.model.principal_investigator,
                func.group_concat(func.distinct(self.model.specialty_name)).label("specialty_names"),
                func.min(self.model.registration_time).label("registration_time"),
            )
            .filter(
                func.trim(func.coalesce(self.model.institution_name, "")) != "",
                func.trim(func.coalesce(self.model.principal_investigator, "")) != "",
            )
            .group_by(self.model.institution_name, self.model.principal_investigator)
            .order_by(func.count().desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            {
                "institution_name": (r[0] or ""),
                "principal_investigator": (r[1] or ""),
                "specialty_names": (r[2] or ""),
                "registration_time": (r[3] or ""),
            }
            for r in rows
        ]
