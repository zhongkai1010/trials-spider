"""cde_review_supplement -- Repository"""

from typing import Optional

from databse.models import CDEReviewSupplement
from databse.repositories.base import BaseRepository


class CDEReviewSupplementRepository(BaseRepository[CDEReviewSupplement]):
    model = CDEReviewSupplement

    def get_by_accept_id(self, accept_id: str) -> Optional[CDEReviewSupplement]:
        return self.get_or_none(accept_id=accept_id)
