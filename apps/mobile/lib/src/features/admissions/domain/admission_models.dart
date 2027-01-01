/// Immutable screen read models. Official transitions and eligibility are
/// decided by the server, never by the UI or a local/offline copy.
class AdmissionCampaign {
  const AdmissionCampaign({
    required this.id,
    required this.slug,
    required this.title,
    required this.state,
    required this.version,
    required this.programId,
    required this.yearId,
    required this.curriculumId,
    required this.opensAt,
    required this.closesAt,
    this.summary = '',
    this.instructions = '',
    this.availability,
    this.capacity,
    this.feeMinor = 0,
    this.currency = 'USD',
    this.studyMode = 'on_campus',
    this.contactEmail,
    this.campusLabel,
    this.intakeLabel,
    this.eligibilitySummary,
  });
  final String id, slug, title, state, programId, yearId, curriculumId;
  final String summary, instructions, opensAt, closesAt;
  final String? availability;
  final int version;
  final int? capacity;
  final int feeMinor;
  final String currency, studyMode;
  final String? contactEmail, campusLabel, intakeLabel, eligibilitySummary;
  String get feeLabel => feeMinor == 0
      ? 'Sans frais de candidature'
      : 'Frais annoncés : ${(feeMinor / 100).toStringAsFixed(2)} $currency (paiement non géré ici)';
}

class AdmissionRequirement {
  const AdmissionRequirement({
    this.id,
    required this.code,
    required this.label,
    required this.required,
    required this.documentRequired,
    this.description,
  });
  final String? id, description;
  final String code, label;
  final bool required, documentRequired;
}

class CampaignDetail {
  const CampaignDetail(this.campaign, this.requirements);
  final AdmissionCampaign campaign;
  final List<AdmissionRequirement> requirements;
}

class CandidateApplication {
  const CandidateApplication({
    required this.id,
    required this.campaignId,
    required this.givenNames,
    required this.familyName,
    required this.state,
    required this.version,
    this.birthDate,
    this.nationality,
    this.email,
    this.phone,
    this.city,
    this.address,
    this.countryCode,
    this.gender,
  });
  final String id, campaignId, givenNames, familyName, state;
  final String? birthDate,
      nationality,
      email,
      phone,
      city,
      address,
      countryCode,
      gender;
  final int version;
  String get fullName => '$familyName $givenNames';
}

class CandidateDocument {
  const CandidateDocument({
    required this.id,
    required this.requirementCode,
    required this.name,
    required this.contentType,
    required this.size,
    required this.state,
    this.reviewState,
    this.reviewNote,
  });
  final String id, requirementCode, name, contentType, state;
  final int size;
  final String? reviewState, reviewNote;
}

class CandidateDetail {
  const CandidateDetail({
    required this.application,
    required this.requirements,
    required this.documents,
    required this.missing,
    required this.consents,
    required this.status,
    this.reason,
  });
  final CandidateApplication application;
  final List<AdmissionRequirement> requirements;
  final List<CandidateDocument> documents;
  final List<String> missing, consents;
  final String status;
  final String? reason;
}

class ReviewSummary {
  const ReviewSummary({
    required this.id,
    required this.state,
    required this.version,
    this.assignedTo,
    this.reason,
  });
  final String id, state;
  final int version;
  final String? assignedTo, reason;
}

class AdmissionQueueItem {
  const AdmissionQueueItem({
    required this.applicationId,
    required this.name,
    required this.campaignId,
    required this.programId,
    required this.title,
    this.review,
  });
  final String applicationId, name, campaignId, programId, title;
  final ReviewSummary? review;
}

class AdmissionReviewDetail {
  const AdmissionReviewDetail({
    required this.review,
    required this.campaignId,
    required this.programId,
    required this.yearId,
    required this.curriculumId,
    required this.title,
    required this.documents,
    this.name,
    this.birthDate,
    this.nationality,
    this.email,
    this.phone,
    this.city,
  });
  final ReviewSummary review;
  final String campaignId, programId, yearId, curriculumId, title;
  final String? name, birthDate, nationality, email, phone, city;
  final List<CandidateDocument> documents;
}

/// French display labels are not a second implementation of the business rules.
String admissionStatus(String value) => switch (value) {
      'draft' => 'Brouillon',
      'published' => 'Publiée',
      'closed' => 'Clôturée',
      'archived' => 'Archivé',
      'open' => 'Ouverte',
      'upcoming' => 'À venir',
      'deadline_passed' => 'Date limite dépassée',
      'submitted' => 'Soumis',
      'pending' => 'À examiner',
      'in_review' => 'En cours d’examen',
      'correction_required' => 'Correction demandée',
      'complete' => 'Complet',
      'eligible' => 'Éligible',
      'waitlisted' => 'Liste d’attente',
      'admitted' => 'Admis',
      'refused' => 'Refusé',
      'withdrawn' => 'Retiré',
      'accepted' => 'Acceptée',
      'rejected' => 'Refusée',
      'uploaded' => 'Déposée',
      'replaced' => 'Remplacée',
      'deleted' => 'Supprimée',
      'active' => 'Actif',
      'enrolled' => 'Inscrit',
      'suspended' => 'Suspendu',
      'graduated' => 'Diplômé',
      'completed' => 'Clôturée',
      'cancelled' => 'Annulée',
      _ => 'État à vérifier',
    };
