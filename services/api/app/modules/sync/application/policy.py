"""Rules shared by the read and write sides of sync."""


class SyncPolicy:
    MAX_BATCH = 100
    MAX_PULL = 500
