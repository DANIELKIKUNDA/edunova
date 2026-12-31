"""Rules deciding whether an official document may be issued, and on what evidence."""
import hashlib
import json

from app.modules.official_documents.domain.model import DocumentState

ISSUABLE_KINDS = ('attestation', 'transcript', 'diploma', 'certificate', 'duplicate', 'admin_correction')


def ensure_request_issuable(request):
    if request.state != 'approved':
        raise ValueError('official_document_request_not_approved')
    if request.kind not in ISSUABLE_KINDS:
        raise ValueError('official_document_kind_not_supported')


def document_title(title):
    title = title.strip()
    if not 5 <= len(title) <= 200:
        raise ValueError('official_document_title_invalid')
    return title


def ensure_student_of_institution(student, institution_id):
    if not student or student.institution_id != institution_id:
        raise ValueError('official_document_student_invalid')


def ensure_not_already_issued(existing_document):
    if existing_document:
        raise ValueError('official_document_already_issued')


def latest_published_pass(passes):
    """Diploma issuance rests on the most recent published jury evidence with all required credits."""
    found = [(session, outcome) for session, outcome in passes
             if session.state == 'published' and outcome.decision == 'pass'
             and outcome.credits_earned >= outcome.credits_required]
    if not found:
        raise ValueError('official_document_published_pass_jury_required')
    found.sort(key=lambda x: (x[0].updated_at, x[0].id), reverse=True)
    return found[0]


def ensure_completed_registration(registrations, institution_id, session):
    """The registration must be completed in the exact academic scope of the jury session."""
    if not any(r.institution_id == institution_id and r.academic_year_id == session.academic_year_id
               and r.curriculum_id == session.curriculum_id and r.cohort_id == session.cohort_id
               and r.state == 'completed' for r in registrations):
        raise ValueError('official_document_completed_registration_required')


def transcript_courses(registrations, course_registrations):
    """Decided courses of the enrolled or completed registrations, in transcript order."""
    registrations = sorted(registrations, key=lambda r: (r.academic_year_id, r.id))
    ids = {r.id for r in registrations if r.state in {'enrolled', 'completed'}}
    courses = sorted(
        (c for c in course_registrations if c.registration_id in ids and c.state in {'validated', 'failed'}),
        key=lambda c: (c.semester, c.course_code or '', c.course_title, c.id))
    if not courses:
        raise ValueError('official_document_transcript_results_missing')
    return courses


def transcript_lines(courses, published_results):
    """(printed lines, evidence hash). Every course needs a matching published result."""
    ledger = {x.course_registration_id: x for x in published_results}
    if any(c.id not in ledger for c in courses):
        raise ValueError('official_document_transcript_published_provenance_required')
    lines, proof = [], []
    for c in courses:
        result = ledger[c.id]
        expected = 'validated' if result.passed else 'failed'
        if c.state != expected:
            raise ValueError('official_document_transcript_state_provenance_mismatch')
        cr = '' if c.credits is None else f'{c.credits:g}'
        outcome = 'REUSSI' if result.passed else 'ECHEC'
        lines.append(f'S{c.semester} | {c.course_code or "-"} | {c.course_title} | {cr} cr | {result.percent:.2f}% | {outcome}')
        proof.append({'course_registration_id': c.id, 'curriculum_course_id': c.curriculum_course_id,
                      'code': c.course_code, 'title': c.course_title, 'semester': c.semester, 'credits': c.credits,
                      'state': c.state.value, 'gradebook_id': result.gradebook_id, 'offering_id': result.offering_id,
                      'percent': result.percent, 'passed': result.passed,
                      'result_evidence_hash': result.evidence_hash, 'published_at': result.published_at.isoformat()})
    evidence = hashlib.sha256(json.dumps(proof, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return lines, evidence


def ensure_replacement_source_named(document_id):
    if not document_id:
        raise ValueError('official_document_duplicate_source_required')


def ensure_replaceable(original, student, request_kind):
    """Only an issued document of the same student is replaced; a duplicate is never duplicated."""
    if not original or original.student_id != student.id:
        raise ValueError('official_document_duplicate_source_invalid')
    if request_kind == 'duplicate' and original.kind == 'duplicate':
        raise ValueError('official_document_duplicate_chain_forbidden')
    if original.state != DocumentState.ISSUED:
        raise ValueError('official_document_duplicate_original_not_active')


def ensure_published_template(template):
    if not template:
        raise ValueError('official_document_published_template_required')


def ensure_template_publishable(template):
    if not template or template.state != 'draft':
        raise ValueError('official_document_template_not_draft')


def ensure_active_document_revoked(revoked_documents):
    """Only an issued document can be revoked: exactly one must have left that state."""
    if revoked_documents != 1:
        raise ValueError('official_document_not_active')


def ensure_replacement_source_revoked(revoked_documents):
    """A corrected document only replaces an original that was still issued."""
    if revoked_documents != 1:
        raise ValueError('official_document_replacement_source_not_active')


def revocation_reason(reason):
    reason = reason.strip()
    if not 5 <= len(reason) <= 1000:
        raise ValueError('official_document_revocation_reason_invalid')
    return reason


# Tokens come from token_urlsafe(32); anything shorter is not looked up.
MIN_VERIFICATION_TOKEN_CHARS = 32


def could_be_verification_token(token) -> bool:
    return len(token) >= MIN_VERIFICATION_TOKEN_CHARS


def ensure_document_staff(allowed):
    if not allowed:
        raise PermissionError('official_document_staff_required')


def ensure_document_governance(allowed):
    """Models and revocations engage the institution, issuing is daily work."""
    if not allowed:
        raise PermissionError('official_document_governance_required')


_HELD_KINDS = {'transcript': 'transcript', 'diploma': 'diploma', 'attestation': 'attestation', 'certificate': 'attestation'}


def held_process(kind):
    """The process an unpaid debt may stop, if any."""
    return _HELD_KINDS.get(str(kind))
