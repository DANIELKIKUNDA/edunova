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
