import pytest

from app.modules.library.domain.policies import decode_cursor, encode_cursor


def test_cursor_round_trip_and_bounds():
    assert decode_cursor(encode_cursor(40)) == 40
    with pytest.raises(ValueError, match="invalid_library_cursor"):
        decode_cursor(encode_cursor(10_000_001))


def test_only_a_published_course_is_published():
    from types import SimpleNamespace
    from app.modules.library.domain.model import LibraryCourse, PublicationState
    shown = [s for s in PublicationState
             if LibraryCourse.is_published.fget(SimpleNamespace(publication_state=s))]
    assert shown == [PublicationState.PUBLISHED]
