from app.modules.admissions_catalog.domain.model import CampaignState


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
