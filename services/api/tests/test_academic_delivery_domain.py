"""Pure tests of the academic delivery rules."""
from types import SimpleNamespace

import pytest

from app.modules.academic_delivery.domain.model import PublishedCourseResult
from app.modules.academic_delivery.domain.policies import ensure_offering_fits_curriculum


def test_an_offering_belongs_to_the_curriculum_academic_year():
    curriculum = SimpleNamespace(program_unit_id="p", effective_academic_year_id="y1")
    cohort = SimpleNamespace(program_unit_id="p")
    semester = SimpleNamespace(id="s1", kind="semester", parent_id="y1")
    ensure_offering_fits_curriculum(cohort, semester, curriculum)
    with pytest.raises(ValueError, match="academic_delivery_academic_year_mismatch"):
        ensure_offering_fits_curriculum(cohort, SimpleNamespace(id="s2", kind="semester", parent_id="y2"),
                                        curriculum)


def test_a_published_result_is_immutable():
    result = PublishedCourseResult("r", "i", "s", "a", "cr", "cc", "o", "g", 50.0, True, "h", "u", None)
    result.ensure_replays(result)
    with pytest.raises(ValueError, match="academic_delivery_published_result_already_recorded"):
        result.ensure_replays(SimpleNamespace(institution_id="i", student_id="s", gradebook_id="g",
                                              evidence_hash="other"))


def test_a_failed_course_stays_assessable():
    import pytest
    from app.modules.academic_delivery.domain.policies import ensure_course_is_active
    ensure_course_is_active('failed')
    with pytest.raises(PermissionError, match='academic_delivery_course_not_active'):
        ensure_course_is_active('validated')


def test_eligibility_states():
    from app.modules.academic_delivery.domain.policies import is_active_student, is_current_registration
    assert is_active_student('active') and not is_active_student('suspended')
    assert is_current_registration('enrolled') and not is_current_registration('completed')
