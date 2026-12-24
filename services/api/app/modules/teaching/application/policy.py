"""Rules shared by the read and write sides of teaching."""
from app.modules.teaching.domain.policies import COURSE_FILE_MAX_BYTES


class TeachingPolicy:
 storage=None
 scanner=None
 notifier=None
 FILE_MAX_BYTES=COURSE_FILE_MAX_BYTES
