from datetime import UTC, datetime, timedelta

import pytest

from app.modules.teaching.domain.model import (
    CourseOffering, CourseState, Syllabus, SyllabusState, TeacherAssignment, TeacherRole, TeachingSession)

NOW = datetime(2026, 10, 8, tzinfo=UTC)


def offering(state=CourseState.DRAFT):
    return CourseOffering('o', 'i', 'c', 'co', 'p', 'label', state, 1, NOW, NOW)


def test_offering_needs_a_teacher_before_publication():
    with pytest.raises(ValueError, match='teaching_teacher_required_before_publish'):
        offering().publish(1, (), NOW)
    assert offering().publish(1, ('teacher',), NOW).state == CourseState.PUBLISHED


def test_session_must_end_after_it_starts_and_stays_once_completed():
    with pytest.raises(ValueError, match='teaching_invalid_session_time'):
        TeachingSession.plan('s', 'i', 'o', title='t', starts_at=NOW, ends_at=NOW, created_by='a', now=NOW)
    session = TeachingSession.plan('s', 'i', 'o', title='t', starts_at=NOW,
                                   ends_at=NOW + timedelta(hours=1), created_by='a', now=NOW)
    done = session.complete(1, 'summary', '', NOW)
    with pytest.raises(ValueError, match='teaching_completed_session_immutable'):
        done.cancel(2, NOW)


def test_published_offering_keeps_a_lead_teacher():
    lead = TeacherAssignment('a', 'i', 'o', 't', TeacherRole.LEAD, True, NOW)
    with pytest.raises(ValueError, match='teaching_lead_required'):
        lead.deactivate((lead,), offering(CourseState.PUBLISHED))


def test_syllabus_approval_requires_topics():
    syllabus = Syllabus('s', 'i', 'o', 1, 't', '', (), SyllabusState.DRAFT, 1, 'a', None, NOW, NOW)
    with pytest.raises(ValueError, match='teaching_syllabus_topic_required'):
        syllabus.approve(1, (), 'a', NOW)


def test_course_completion_is_a_rounded_percentage():
    from app.modules.teaching.domain.policies import completion_percent
    assert completion_percent(2, 3) == 67 and completion_percent(0, 0) == 0


def test_an_unpublished_resource_is_only_visible_to_its_creator():
    from app.modules.teaching.domain.model import CourseResource, ResourceState
    def resource(state):
        return CourseResource('r', 'i', 'o', 't', 'file', 'u', None, state, 1, 'author', NOW, NOW)
    assert resource(ResourceState.DRAFT).is_visible_to('author')
    assert not resource(ResourceState.DRAFT).is_visible_to('other')
    assert resource(ResourceState.PUBLISHED).is_visible_to('other')


def test_only_faculty_administrators_are_limited_to_their_units():
    from app.modules.access_control.application.contracts import Permission as P, default_rights
    assert default_rights('admin').units_for(P.COURSES_OPEN) is None
    assert default_rights('faculty_admin', frozenset({'f'})).units_for(P.COURSES_OPEN) == {'f'}
    assert default_rights('faculty_admin').units_for(P.COURSES_OPEN) == frozenset()
