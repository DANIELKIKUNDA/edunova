from datetime import UTC, datetime, timedelta

import pytest

from app.modules.assignments.domain.model import Assignment

NOW = datetime(2026, 10, 8, tzinfo=UTC)


def assignment():
    return Assignment.create('a', 'i', 'o', title='TP', instructions='', kind='individual', opens_at=None,
                             due_at=NOW, closes_at=NOW, max_attempts=1, max_score=20,
                             created_by='t', now=NOW).publish(1, (), NOW)


def test_no_file_is_accepted_once_the_work_is_closed():
    later = NOW + timedelta(days=1)
    with pytest.raises(ValueError, match='assignment_not_open'):
        assignment().ensure_can_receive_file('s', 0, lambda: (), later)
    assignment().ensure_can_receive_file('s', 0, lambda: (), NOW)
