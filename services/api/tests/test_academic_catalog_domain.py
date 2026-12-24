"""Pure tests of the curriculum rules."""
from types import SimpleNamespace

import pytest

from app.modules.academic_catalog.domain.policies import ensure_prerequisite_keeps_graph_acyclic


def test_a_prerequisite_cannot_close_a_cycle():
    existing = [SimpleNamespace(course_id="b", required_course_id="a")]
    with pytest.raises(ValueError, match="academic_catalog_prerequisite_cycle"):
        ensure_prerequisite_keeps_graph_acyclic(["a", "b"], existing, "a", "b")


def test_a_course_is_not_its_own_prerequisite():
    with pytest.raises(ValueError, match="academic_catalog_self_prerequisite"):
        ensure_prerequisite_keeps_graph_acyclic(["a"], [], "a", "a")


def test_curricula_are_not_edited_by_faculty_admins():
    from app.modules.academic_catalog.domain.policies import CURRICULUM_EDITOR_ROLES
    assert 'academic_admin' in CURRICULUM_EDITOR_ROLES and 'faculty_admin' not in CURRICULUM_EDITOR_ROLES


def test_only_a_published_curriculum_is_published():
    from app.modules.academic_catalog.domain.model import CurriculumState, CurriculumVersion
    def version(state):
        return CurriculumVersion('c', 'i', 'p', 'C', 't', 1, state, 'y', None, 1, 'a', None, None)
    assert version(CurriculumState.PUBLISHED).is_published
    assert not version(CurriculumState.RETIRED).is_published
