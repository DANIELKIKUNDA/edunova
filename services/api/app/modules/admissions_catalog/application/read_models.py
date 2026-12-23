from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PublicCampaignList:
    institution: object
    campaigns: tuple  # (campaign, availability)


@dataclass(frozen=True, slots=True)
class PublicCampaignDetail:
    institution: object
    program: object
    academic_year: object
    curriculum: object
    campaign: object
    requirements: tuple
    availability: str
