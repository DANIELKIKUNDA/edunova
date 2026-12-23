"""What other contexts may ask Teaching. Read only."""
from __future__ import annotations


class TeachingAccessQueries:
    def __init__(self, repository, teaching_service):
        self.repository = repository
        self.teaching_service = teaching_service

    def offering(self, institution_id: str, offering_id: str):
        return self.repository.offering(institution_id, offering_id)

    def assignment(self, offering_id: str, account_id: str):
        return self.repository.assignment(offering_id, account_id)

    def my_offerings(self, actor: str, institution_id: str):
        """The canonical visibility rule, including a faculty's own units."""
        return self.teaching_service.my_offerings(actor, institution_id)
