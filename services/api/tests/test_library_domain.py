import pytest

from app.modules.library.domain.policies import decode_cursor, encode_cursor


def test_cursor_round_trip_and_bounds():
    assert decode_cursor(encode_cursor(40)) == 40
    with pytest.raises(ValueError, match="invalid_library_cursor"):
        decode_cursor(encode_cursor(10_000_001))
