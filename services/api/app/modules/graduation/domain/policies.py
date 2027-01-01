from __future__ import annotations


def ensure_member(member):
    if not member:
        raise PermissionError('campus_membership_required')


def ensure_may(allowed):
    if not allowed:
        raise PermissionError('graduation_not_allowed')


def ensure_final(cohort):
    if not cohort.is_final:
        raise ValueError('graduation_not_last_year')


def check_text(terms, lines):
    """What the person who checks is shown: the basis of their agreement."""
    head = f'{terms.grade}|{terms.title}|{terms.required_credits}|{terms.honour_basis}|{terms.conferred_on}'
    return '\n'.join([head, *(f'{x.student_id}|{x.version}|{x.credits}|{x.average}|{x.honour}|{x.problem}|{",".join(x.evidence)}'
                              for x in lines)])


def ensure_agreed(checked, agreed):
    if checked != agreed:
        raise ValueError('graduation_changed')


def lines_to_confer(lines):
    ready = [x for x in lines if x.is_ready]
    if not ready:
        raise ValueError('graduation_nobody')
    return ready


def ensure_students_chosen(chosen, known):
    if not chosen or set(chosen) - set(known):
        raise ValueError('graduation_student_not_found')


def ensure_found(award):
    if not award:
        raise ValueError('graduation_award_not_found')
    return award
