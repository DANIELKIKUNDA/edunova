"""Rules shared by the read and write sides of teaching."""


class TeachingPolicy:
 storage=None
 scanner=None
 notifier=None
 FILE_MAX_BYTES=25*1024*1024
