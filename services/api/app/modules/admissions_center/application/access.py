"""Read-only queries that the Admissions center offers to the other contexts."""
from __future__ import annotations

from app.modules.admissions_center.application.contracts import AdmittedApplicant
from app.modules.admissions_center.domain.model import ReviewState


class AdmissionQueries:
    def __init__(self, reviews, applications, campaigns):
        self.reviews = reviews
        self.applications = applications
        self.campaigns = campaigns

    def admitted_applicant(self, institution_id: str, review_id: str) -> AdmittedApplicant | None:
        """None unless this institution admitted the review."""
        review = self.reviews.get(review_id)
        if not review or review.institution_id != institution_id or review.state != ReviewState.ADMITTED:
            return None
        app = self.applications.get(review.application_id)
        campaign = self.campaigns.campaign_any(app.campaign_id)
        return AdmittedApplicant(
            review_id, app.id, app.account_id,
            campaign.program_unit_id if campaign else None,
            campaign.curriculum_id if campaign else None,
            campaign.academic_year_id if campaign else None,
            app.given_names, app.family_name, app.birth_date, app.nationality_code,
            app.email, app.phone_number)
