"""Read side of the admission campaigns: nothing here writes."""
from app.modules.admissions_catalog.application.read_models import PublicCampaignDetail, PublicCampaignList
from app.modules.admissions_catalog.domain.policies import availability, publication_issues


class AdmissionCampaignQueries:
    def __init__(self, repo, access, academic, now):
        self.repo = repo
        self.access = access
        self.academic = academic
        self.now = now

    def validate(self, actor_id, institution_id, campaign_id):
        if not self.access.active_member(institution_id, actor_id):
            raise PermissionError("campus_membership_required")
        campaign = self.repo.campaign(institution_id, campaign_id)
        if not campaign:
            raise ValueError("admissions_campaign_not_found")
        requirements = self.repo.requirements(campaign_id)
        curriculum = self.academic.curriculum(institution_id, campaign.curriculum_id)
        issues = publication_issues(campaign, requirements, bool(curriculum and curriculum.published))
        blocking = sum(x["severity"] == "blocking" for x in issues)
        return {"campaign_id": campaign_id, "requirement_count": len(requirements),
                "blocking_count": blocking, "issues": issues, "publishable": not blocking}

    def public_detail(self, institution_slug, campaign_slug):
        missing = ValueError("admissions_public_campaign_not_found")
        institution = self.access.public_institution_by_slug(institution_slug.strip().lower())
        if not institution or not institution.active:
            raise missing
        campaign = self.repo.public_by_slug(institution.id, campaign_slug.strip().lower())
        if not campaign:
            raise missing
        unit = self.access.unit(institution.id, campaign.program_unit_id)
        program = self.access.unit_label(institution.id, campaign.program_unit_id)
        year = self.access.period_label(institution.id, campaign.academic_year_id)
        curriculum = self.academic.curriculum(institution.id, campaign.curriculum_id)
        if not unit or not unit.active or not year or not curriculum or not curriculum.published:
            raise missing
        return PublicCampaignDetail(institution, program, year, curriculum, campaign,
                                    self.repo.requirements(campaign.id), availability(campaign, self.now()))

    def public_list(self, institution_slug):
        institution = self.access.public_institution_by_slug(institution_slug.strip().lower())
        if not institution or not institution.active:
            raise ValueError("admissions_public_institution_not_found")
        rows = self.repo.list(institution.id, public_only=True)
        return PublicCampaignList(institution, tuple((c, availability(c, self.now())) for c in rows))
