"""Read side of the admission campaigns: nothing here writes."""
from app.modules.admissions_catalog.application.read_models import PublicCampaignDetail, PublicCampaignList
from app.modules.admissions_catalog.domain.policies import availability, publication_issues, can_manage_campaigns, ensure_campaign_scope, is_faculty_scoped


class AdmissionCampaignQueries:
    def __init__(self, repo, access, academic, now):
        self.repo = repo
        self.access = access
        self.academic = academic
        self.now = now

    def _manager(self, actor_id, institution_id):
        member = self.access.active_member(institution_id, actor_id)
        if not member:
            raise PermissionError("campus_membership_required")
        if not can_manage_campaigns(member.role):
            raise PermissionError("campus_role_forbidden")
        return member

    def _campaign(self, actor_id, institution_id, campaign_id):
        member = self._manager(actor_id, institution_id)
        campaign = self.repo.campaign(institution_id, campaign_id)
        if not campaign:
            raise ValueError("admissions_campaign_not_found")
        if is_faculty_scoped(member.role):
            ensure_campaign_scope(member.role, campaign.program_unit_id,
                                  self.access.unit_subtree_ids(institution_id, member.unit_id))
        return campaign

    def list_managed(self, actor_id, institution_id):
        member = self._manager(actor_id, institution_id)
        campaigns = self.repo.list(institution_id)
        if not is_faculty_scoped(member.role):
            return campaigns
        allowed = self.access.unit_subtree_ids(institution_id, member.unit_id)
        return tuple(c for c in campaigns if c.program_unit_id in allowed)

    def detail_managed(self, actor_id, institution_id, campaign_id):
        campaign = self._campaign(actor_id, institution_id, campaign_id)
        return campaign, self.repo.requirements(campaign_id)

    def validate(self, actor_id, institution_id, campaign_id):
        campaign = self._campaign(actor_id, institution_id, campaign_id)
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
