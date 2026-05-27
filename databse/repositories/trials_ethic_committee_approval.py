"""trials_ethic_committee_approval -- Repository

伦理委员会审批汇总表按 (name, third_party_id, source) upsert
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from databse.models import TrialEthicCommitteeApproval
from databse.repositories.base import BaseRepository


class TrialsEthicCommitteeApprovalRepository(BaseRepository[TrialEthicCommitteeApproval]):
    model = TrialEthicCommitteeApproval

    def count_candidates(self, *, category: str, is_manual: int = 0) -> int:
        """按 category 和 is_manual 统计候选记录总数.

        Args:
            category: 语言分类（cn_pure/eng_pure/cn_eng_mixed 等）
            is_manual: 是否手动录入（0/1），默认 0

        Returns:
            符合条件的记录总数
        """
        return (
            self.session.query(self.model)
            .filter(self.model.category == category, self.model.is_manual == is_manual)
            .count()
        )

    def count_all_non_manual(self) -> int:
        """统计 is_manual=0 的记录总数.

        查询 trials_ethic_committee_approval 表中 is_manual == 0 的记录数。

        Returns:
            非手动记录总数
        """
        return self.session.query(self.model).filter(self.model.is_manual == 0).count()

    def fetch_candidates_range(
        self,
        offset: int,
        limit: int,
        *,
        category: str,
        is_manual: int = 0,
    ) -> List[Dict[str, Any]]:
        """按条件分页查询候选记录.

        Args:
            offset: 偏移量（从 0 开始）
            limit: 每页条数
            category: 语言分类
            is_manual: 是否手动录入（0/1），默认 0

        Returns:
            字典列表，每条包含 id/name/clean_name/category/source/third_party_id/is_manual
        """
        rows = (
            self.session.query(self.model)
            .filter(self.model.category == category, self.model.is_manual == is_manual)
            .order_by(self.model.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
                "category": str(getattr(r, "category") or ""),
                "source": str(getattr(r, "source") or ""),
                "third_party_id": str(getattr(r, "third_party_id") or ""),
                "is_manual": int(getattr(r, "is_manual") or 0),
            }
            for r in rows
        ]

    def fetch_all_candidates(self) -> List[Dict[str, Any]]:
        """查询所有已清洗的候选记录（is_manual=0 且 clean_name 非空）.

        用于 8_group_merge 分组聚合。
        按 clean_name、id 升序排列。

        Returns:
            字典列表，每条包含 id/name/clean_name/contact_name/contact_phone/contact_email/contact_address
        """
        rows = (
            self.session.query(self.model)
            .filter(
                self.model.is_manual == 0,
                self.model.clean_name.isnot(None),
                self.model.clean_name != "",
            )
            .order_by(self.model.clean_name, self.model.id)
            .all()
        )
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or "").strip(),
                "contact_name": str(getattr(r, "contact_name") or "").strip(),
                "contact_phone": str(getattr(r, "contact_phone") or "").strip(),
                "contact_email": str(getattr(r, "contact_email") or "").strip(),
                "contact_address": str(getattr(r, "contact_address") or "").strip(),
            }
            for r in rows
        ]

    def fetch_all_non_manual_range(
        self,
        offset: int,
        limit: int,
    ) -> List[Dict[str, Any]]:
        """分页查询 is_manual=0 的记录.

        按 id 升序分页查询 is_manual=0 的记录。
        用于 10_match_ethic 多线程分页处理。

        Args:
            offset: 偏移量（从 0 开始）
            limit: 每页条数

        Returns:
            字典列表，每条包含 id、name 和 clean_name 字段
        """
        rows = (
            self.session.query(self.model)
            .filter(self.model.is_manual == 0)
            .order_by(self.model.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
            }
            for r in rows
        ]

    def update_name_clean_name(self, record_id: int, clean_name: str) -> None:
        """更新 clean_name 字段.

        按主键 id 查询记录，仅更新 clean_name 字段并提交事务。

        Args:
            record_id: 记录主键 id
            clean_name: 新的清洗后名称
        """
        inst = self.session.get(self.model, record_id)
        if inst:
            setattr(inst, "clean_name", clean_name)
            self.session.commit()

    def update_clean_name_and_set_manual(self, record_id: int, clean_name: str) -> None:
        """更新 clean_name 并标记 is_manual=1.

        按主键 id 查询记录，更新 clean_name 字段并将 is_manual 置为 1，
        然后提交事务。

        Args:
            record_id: 记录主键 id
            clean_name: 新的清洗后名称
        """
        inst = self.session.get(self.model, record_id)
        if inst:
            setattr(inst, "clean_name", clean_name)
            setattr(inst, "is_manual", 1)
            self.session.commit()

    def update_clean_name_and_category(self, record_id: int, clean_name: str, category: str) -> None:
        """更新 clean_name 和 category 字段.

        按主键 id 查询记录，同时更新 clean_name 和 category 并提交事务。
        用于清洗 worker 中 name 类型发生变化时同步更新。

        Args:
            record_id: 记录主键 id
            clean_name: 新的清洗后名称
            category: 语言分类（cn_pure/eng_pure/cn_eng_mixed 等）
        """
        inst = self.session.get(self.model, record_id)
        if inst:
            setattr(inst, "clean_name", clean_name)
            setattr(inst, "category", category)
            self.session.commit()

    def upsert(
        self,
        name: str,
        third_party_id: str,
        source: str,
        clean_name: Optional[str] = None,
        approval_date: Optional[str] = None,
        review_conclusion: Optional[str] = None,
        approval_number: Optional[str] = None,
        contact_name: Optional[str] = None,
        contact_phone: Optional[str] = None,
        contact_email: Optional[str] = None,
        contact_address: Optional[str] = None,
        category: Optional[str] = None,
        is_manual: int = 0,
        is_sync: int = 0,
    ) -> bool:
        """按 (name, third_party_id, source) upsert 伦理委员会审批记录.

        如果记录已存在且 is_manual=1 则跳过（不覆盖手动维护的数据）。
        存在时仅更新传入的非 None 字段，不存在时新增一条完整记录。

        Args:
            name: 伦理委员会名称
            third_party_id: 第三方数据源 ID
            source: 来源（cde_trial/ctr_trial 等）
            clean_name: 清洗后名称
            approval_date: 批准日期
            review_conclusion: 审查结论
            approval_number: 批准文号
            contact_name: 联系人姓名
            contact_phone: 联系人电话
            contact_email: 联系人邮箱
            contact_address: 联系人地址
            category: 语言分类
            is_manual: 是否手动录入（0/1）
            is_sync: 是否已同步（0/1）

        Returns:
            True 表示 upsert 成功，False 表示 name 或 source 为空
        """
        n = (name or "").strip()
        tpid = (third_party_id or "").strip()
        src = (source or "").strip()
        if not n or not src:
            return False

        existing = self.get_or_none(name=n, third_party_id=tpid, source=src)

        if existing:
            if int(getattr(existing, "is_manual") or 0):
                return True
            if clean_name is not None:
                setattr(existing, "clean_name", clean_name)
            if approval_date is not None:
                setattr(existing, "approval_date", approval_date)
            if review_conclusion is not None:
                setattr(existing, "review_conclusion", review_conclusion)
            if approval_number is not None:
                setattr(existing, "approval_number", approval_number)
            if contact_name is not None:
                setattr(existing, "contact_name", contact_name)
            if contact_phone is not None:
                setattr(existing, "contact_phone", contact_phone)
            if contact_email is not None:
                setattr(existing, "contact_email", contact_email)
            if contact_address is not None:
                setattr(existing, "contact_address", contact_address)
            if category is not None:
                setattr(existing, "category", category)
            setattr(existing, "is_manual", is_manual)
            setattr(existing, "is_sync", 1 if int(is_sync) == 1 else 0)
            self.session.commit()
        else:
            self.session.add(
                self.model(
                    name=n,
                    clean_name=clean_name,
                    third_party_id=tpid,
                    approval_date=approval_date,
                    review_conclusion=review_conclusion,
                    approval_number=approval_number,
                    contact_name=contact_name,
                    contact_phone=contact_phone,
                    contact_email=contact_email,
                    contact_address=contact_address,
                    category=category,
                    source=src,
                    is_manual=is_manual,
                    is_sync=1 if int(is_sync) == 1 else 0,
                )
            )
            self.session.commit()
        return True
