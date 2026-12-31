"""Who may act as staff of placements."""

# The academic officers; a plain institution administrator is not one of them.

def ensure_academic_officer(allowed) -> None:
    if not allowed:
        raise PermissionError('placement_academic_officer_required')
