"""Decisions of the delivery domain."""


# --- business values held by the domain
from app.modules.delivery.domain.model import bounded_grant_ttl

def test_grant_lifetime_is_bounded():
    assert (bounded_grant_ttl(1), bounded_grant_ttl(300), bounded_grant_ttl(5000)) == (30, 300, 900)


def test_only_a_published_course_is_delivered():
    from types import SimpleNamespace
    from app.modules.library.application.contracts import LibraryCourse
    draft = SimpleNamespace(publication_state=SimpleNamespace(value="draft"))
    assert not LibraryCourse.is_published.fget(draft)
