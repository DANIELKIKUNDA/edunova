"""Curriculum rules that span several objects."""
from app.modules.academic_catalog.domain.model import CurriculumState

MINIMUM_STATUSES = {'passed', 'validated', 'completed'}
CURRICULUM_EDITOR_ROLES = frozenset({'owner', 'rector', 'admin', 'academic_admin'})


def is_faculty_scoped(role) -> bool:
    # The published language of Campus is consumed as a stable role value.
    return role == 'faculty_admin'


def ensure_clone_source(source):
    if not source or source.state not in {CurriculumState.PUBLISHED, CurriculumState.RETIRED}:
        raise ValueError('academic_catalog_clone_source_required')


def ensure_accepts_prerequisite(curriculum, minimum_status):
    """Prerequisites are edited on drafts only, with a known minimum status."""
    if not curriculum or curriculum.state != CurriculumState.DRAFT:
        raise ValueError('academic_catalog_not_editable')
    if minimum_status not in MINIMUM_STATUSES:
        raise ValueError('academic_catalog_invalid_minimum_status')


def ensure_prerequisite_keeps_graph_acyclic(course_ids, prerequisites, course_id, required_course_id):
    if course_id == required_course_id:
        raise ValueError('academic_catalog_self_prerequisite')
    graph = {x: set() for x in course_ids}
    for p in prerequisites:
        if p.course_id == course_id and p.required_course_id == required_course_id:
            raise ValueError('academic_catalog_prerequisite_exists')
        graph[p.course_id].add(p.required_course_id)
    graph[course_id].add(required_course_id)

    def reaches(start, target, seen):
        if start == target:
            return True
        if start in seen:
            return False
        seen.add(start)
        return any(reaches(n, target, seen) for n in graph.get(start, set()))

    if reaches(required_course_id, course_id, set()):
        raise ValueError('academic_catalog_prerequisite_cycle')


def ensure_cohort_can_follow(curriculum, cohort):
    if not curriculum or curriculum.state != CurriculumState.PUBLISHED:
        raise ValueError('academic_catalog_published_required')
    if not cohort or not cohort.active or cohort.program_unit_id != curriculum.program_unit_id:
        raise ValueError('academic_catalog_compatible_cohort_required')


def ensure_cohort_unbound(binding):
    if binding:
        raise ValueError('academic_catalog_cohort_already_bound')

def ensure_cohort_year_compatible(effective, ancestors):
    """The version applies from its effective year onward, including terms/semesters."""
    if not effective or effective.kind != 'academic_year' or effective.starts_on is None:
        raise ValueError('academic_catalog_cohort_year_mismatch')
    for period in ancestors:
        if not period.active:
            break
        if period.kind == 'academic_year':
            if period.starts_on is not None and period.starts_on >= effective.starts_on:
                return
            break
    raise ValueError('academic_catalog_cohort_year_mismatch')
