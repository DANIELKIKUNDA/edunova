"""Rules shared by the read and write sides of applications."""


class ApplicationPolicy:
 ALLOWED_TYPES={'application/pdf','image/jpeg','image/png','image/webp'}
 MAX_BYTES=12*1024*1024
