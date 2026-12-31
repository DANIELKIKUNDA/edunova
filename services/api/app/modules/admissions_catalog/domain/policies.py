from dataclasses import replace

from app.modules.admissions_catalog.domain.model import CampaignState


def ensure_campaign_prerequisites(institution_active, program, academic_year, curriculum,
                                  program_unit_id, academic_year_id) -> None:
    """A campaign recruits for an active programme and year with a published curriculum."""
    if not institution_active:
        raise ValueError("admissions_institution_not_active")
    if not program or program.kind != "program" or not program.active:
        raise ValueError("admissions_active_program_required")
    if not academic_year or academic_year.kind != "academic_year" or not academic_year.active:
        raise ValueError("admissions_active_academic_year_required")
    if (not curriculum or curriculum.program_unit_id != program_unit_id
            or curriculum.academic_year_id != academic_year_id or not curriculum.published):
        raise ValueError("admissions_published_curriculum_required")


def ensure_slug_is_free(taken) -> None:
    if taken:
        raise ValueError("admissions_slug_exists")


def ensure_requirement_code_is_free(existing) -> None:
    if existing:
        raise ValueError("admissions_requirement_code_exists")


def ensure_requirements_can_be_removed(campaign) -> None:
    """A missing campaign is reported like a locked one."""
    if not campaign or campaign.state != CampaignState.DRAFT:
        raise ValueError("admissions_campaign_not_editable")


def published_campaign(campaign, requirements, curriculum_published: bool, now):
    if not requirements:
        raise ValueError("admissions_requirements_required")
    if any(x["severity"] == "blocking"
           for x in publication_issues(campaign, requirements, curriculum_published)):
        raise ValueError("admissions_campaign_validation_failed")
    return replace(campaign, state=CampaignState.PUBLISHED,
                   row_version=campaign.row_version + 1, published_at=now)


def publication_issues(campaign, requirements, curriculum_published: bool) -> list[dict]:
    issues = []
    def add(severity, kind):
        issues.append({"severity": severity, "kind": kind})
    if not requirements:
        add("blocking", "requirements_required")
    if not any(r.required for r in requirements):
        add("warning", "no_required_requirement")
    if not curriculum_published:
        add("blocking", "published_curriculum_required")
    if campaign.contact_email is None:
        add("warning", "contact_email_missing")
    if not campaign.instructions:
        add("warning", "instructions_missing")
    return issues


def availability(campaign, now) -> str:
    if campaign.state != CampaignState.PUBLISHED:
        return "closed"
    if now < campaign.opens_at:
        return "upcoming"
    if now >= campaign.closes_at:
        return "deadline_passed"
    return "open"


CAMPAIGN_MANAGER_ROLES = frozenset({'owner', 'rector', 'admin', 'academic_admin', 'faculty_admin'})


def can_manage_campaigns(role) -> bool:
    return role in CAMPAIGN_MANAGER_ROLES


def ensure_campaign_scope(role, program_unit_id, allowed_units):
    if role == 'faculty_admin' and program_unit_id not in allowed_units:
        raise PermissionError('campus_scope_forbidden')


def is_faculty_scoped(role):
    return role == 'faculty_admin'
