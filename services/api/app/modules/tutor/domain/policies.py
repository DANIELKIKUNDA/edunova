"""The tutor's pedagogical choice for the next turn."""
from app.modules.tutor.domain.model import TutorDecision, TutorMove


def validated_question(question):
    q=question.strip()
    if len(q)<2: raise ValueError('question_too_short')
    return q


def next_move(session, evidence, prerequisites, source_count, wants_answer):
    """Sources first, then weak prerequisites and repeated errors, then hints before solutions."""
    ev=tuple(evidence); weak=sorted((e for e in ev if e.mastery<0.7 or e.error_count>=2),key=lambda e:(e.mastery,-e.error_count))
    missing=next((p for p in prerequisites if any(e.concept_id==p and (e.mastery<0.7 or e.error_count>=2) for e in ev)),None)
    requires_sources=session.high_stakes or session.course_id is not None
    if session.high_stakes and source_count<1:
        d=TutorDecision(TutorMove.ABSTAIN,'high_stakes_requires_validated_source',session.target_concept_id,'understand',session.hint_level,True,'attach_validated_source')
    elif missing:
        d=TutorDecision(TutorMove.PREREQUISITE,'published_prerequisite_is_weak',missing,'understand',session.hint_level,requires_sources,'repair_prerequisite_then_return')
    elif weak and weak[0].error_count>=2:
        d=TutorDecision(TutorMove.REMEDIATE,'repeated_errors_require_targeted_remediation',weak[0].concept_id,weak[0].bloom_level,session.hint_level,requires_sources,'open_targeted_remediation')
    elif wants_answer:
        d=TutorDecision(TutorMove.EXPLAIN,'explicit_explanation_request',session.target_concept_id,'understand',session.hint_level,requires_sources,'explain_then_check_understanding')
    elif session.hint_level<2 and session.turn_count>0:
        d=TutorDecision(TutorMove.HINT,'progressive_hint_before_solution',session.target_concept_id,'apply',session.hint_level+1,requires_sources,'ask_student_to_retry')
    else:
        d=TutorDecision(TutorMove.SOCRATIC,'elicit_reasoning_before_direct_solution',session.target_concept_id,'analyze',session.hint_level,requires_sources,'ask_one_diagnostic_question')
    return d
