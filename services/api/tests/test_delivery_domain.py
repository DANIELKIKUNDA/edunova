"""Decisions of the delivery domain."""


# --- business values held by the domain
from app.modules.delivery.domain.model import bounded_grant_ttl

def test_grant_lifetime_is_bounded():
    assert (bounded_grant_ttl(1), bounded_grant_ttl(300), bounded_grant_ttl(5000)) == (30, 300, 900)
