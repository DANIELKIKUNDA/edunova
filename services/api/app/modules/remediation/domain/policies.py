"""Remediation rules on a path that may be missing."""


def ensure_current_path(path, expected_version):
    """A missing path reads as a stale one: the caller must reload."""
    if not path or path.row_version != expected_version:
        raise ValueError('remediation_version_conflict')
