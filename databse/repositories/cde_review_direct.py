"""cde_review_direct -- Repository"""

from typing import Optional

from databse.models import CDEReviewDirect
from databse.repositories.base import BaseRepository


class CDEReviewDirectRepository(BaseRepository[CDEReviewDirect]):
    model = CDEReviewDirect

    def get_by_accept_id(self, accept_id: str) -> Optional[CDEReviewDirect]:
        return self.get_or_none(accept_id=accept_id)
