import hashlib
import json
from dataclasses import dataclass
from datetime import datetime

@dataclass(frozen=True, slots=True)
class OfferingCurriculumLink:
    id: str
    institution_id: str
    offering_id: str
    curriculum_id: str
    curriculum_course_id: str
    cohort_id: str
    bound_by: str
    bound_at: datetime

    def ensure_same_institution(self, previous_institution_id: str) -> None:
        """A rebinding never takes over an offering bound by another institution."""
        if previous_institution_id != self.institution_id:
            raise ValueError('academic_delivery_cross_tenant_link')


@dataclass(frozen=True, slots=True)
class PublishedCourseResult:
    id: str
    institution_id: str
    student_id: str
    student_account_id: str
    course_registration_id: str
    curriculum_course_id: str
    offering_id: str
    gradebook_id: str
    percent: float
    passed: bool
    evidence_hash: str
    published_by: str
    published_at: datetime

    def ensure_replays(self, recorded) -> None:
        """Publication is immutable: a retry is accepted, conflicting evidence is rejected."""
        if recorded.institution_id != self.institution_id or recorded.student_id != self.student_id:
            raise ValueError('academic_delivery_published_result_scope_mismatch')
        if recorded.gradebook_id != self.gradebook_id or recorded.evidence_hash != self.evidence_hash:
            raise ValueError('academic_delivery_published_result_already_recorded')

    @classmethod
    def publish(cls, id, institution_id, *, registration, student_account_id, offering_id, gradebook_id,
                percent, passed, components, published_by, now):
        """A gradebook result carries a percentage and a fingerprint of its evidence."""
        if percent is None or not 0 <= float(percent) <= 100:
            raise ValueError('academic_delivery_published_percent_required')
        payload = {'course_registration_id': registration.id, 'curriculum_course_id': registration.curriculum_course_id,
                   'offering_id': offering_id, 'gradebook_id': gradebook_id, 'percent': round(float(percent), 2),
                   'passed': bool(passed), 'components': list(components)}
        evidence = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        return cls(id, institution_id, registration.student_id, student_account_id, registration.id,
                   registration.curriculum_course_id, offering_id, gradebook_id, round(float(percent), 2),
                   bool(passed), evidence, published_by, now)
