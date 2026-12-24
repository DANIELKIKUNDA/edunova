"""Who may act as staff of placements."""

# The academic officers; a plain institution administrator is not one of them.
STAFF_ROLES = frozenset({'owner', 'rector', 'academic_admin'})


def is_staff(role) -> bool:
    return role in STAFF_ROLES
