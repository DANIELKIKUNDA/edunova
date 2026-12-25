"""Read side of sync: never writes."""
from __future__ import annotations
from app.modules.sync.application.policy import SyncPolicy
from app.modules.sync.application.ports import SyncRepository
from app.modules.sync.domain.model import PullPage
from app.modules.sync.domain.policies import bounded_page_limit, ensure_valid_cursor


class SyncQueries(SyncPolicy):
    def __init__(self, repository: SyncRepository, now) -> None:
        self.repository = repository
        self.now = now
    def list_devices(self, *, account_id: str):
        return self.repository.list_devices(account_id=account_id)
    def pull(self, *, account_id: str, device_id: str, cursor: int = 0, limit: int = 200) -> PullPage:
        ensure_valid_cursor(cursor)
        self.repository.assert_device_active(account_id=account_id, device_id=device_id, now=self.now())
        floor = self.repository.retained_floor(account_id=account_id)
        if cursor < floor:
            return PullPage(changes=(), next_cursor=floor, has_more=False, retained_floor=floor, reset_required=True)
        limit = bounded_page_limit(limit, self.MAX_PULL)
        page = self.repository.pull(account_id=account_id, cursor=cursor, limit=limit)
        return PullPage(changes=page.changes, next_cursor=page.next_cursor, has_more=page.has_more, retained_floor=floor, reset_required=False)
    def bootstrap(self, *, account_id: str, device_id: str) -> PullPage:
        self.repository.assert_device_active(account_id=account_id, device_id=device_id, now=self.now())
        page = self.repository.snapshot(account_id=account_id)
        floor = self.repository.retained_floor(account_id=account_id)
        return PullPage(changes=page.changes, next_cursor=page.next_cursor, has_more=False, retained_floor=floor, reset_required=False)
