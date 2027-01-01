"""Rules shared by the read and write sides of sync."""
from app.modules.sync.domain.policies import MAX_PULL_PAGE, MAX_PUSH_BATCH


class SyncPolicy:
    MAX_BATCH = MAX_PUSH_BATCH
    MAX_PULL = MAX_PULL_PAGE
