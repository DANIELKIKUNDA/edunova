import '../domain/admission_models.dart';
import '../domain/staff_admission_models.dart';
import 'admission_ports.dart';

abstract interface class StaffAdmissionQueries {
  Future<List<AdmissionCampaign>> campaigns(String institution);
  Future<CampaignDetail> campaign(String institution, String id);
  Future<List<CurriculumChoice>> curricula(String institution);
  Future<CampaignValidation> validate(String institution, String campaignId);
  Future<List<AdmissionQueueItem>> queue(String institution);
  Future<ReviewWork> review(String institution, String reviewId);
  Future<PrivateDocument> document(
      String institution, String reviewId, CandidateDocument doc);
  Future<List<StaffChoice>> eligibleMembers(
      String institution, String campaignId,
      {bool committee = false});
  Future<List<CommitteeCardData>> committees(String institution);
  Future<CommitteeTally> tally(
      String institution, String committeeId, String reviewId);
  Future<List<CohortChoice>> cohorts(String institution);
  Future<List<StudentSummary>> students(String institution);
  Future<StudentDossier> dossier(String institution, String studentId);
  Future<StudentDossier> myDossier(String institution);
}

abstract interface class StaffAdmissionCommands {
  Future<AdmissionCampaign> createCampaign(
      String institution, CampaignDraft draft);
  Future<void> editCampaign(
      String institution, AdmissionCampaign campaign, CampaignDraft draft);
  Future<void> addRequirement(
      String institution, String campaignId, AdmissionRequirement requirement);
  Future<void> removeRequirement(
      String institution, String campaignId, String requirementId);
  Future<void> transitionCampaign(
      String institution, AdmissionCampaign campaign, String action);
  Future<ReviewSummary> intake(String institution, String applicationId);
  Future<void> assign(
      String institution, ReviewSummary review, String assignee);
  Future<void> reviewDocument(String institution, ReviewSummary review,
      String documentId, String state, String? note);
  Future<void> complete(String institution, ReviewSummary review);
  Future<void> requestCorrection(
      String institution, ReviewSummary review, String reason);
  Future<void> decide(
      String institution, ReviewSummary review, String state, String? reason);
  Future<void> createCommittee(String institution, String campaignId,
      String name, String chair, List<String> members, int quorum);
  Future<void> vote(String institution, String committeeId, String reviewId,
      String recommendation, String? note);
  Future<StudentSummary> matriculate(
      String institution, String reviewId, String cohortId);
  Future<void> correctIdentity(String institution, StudentDossier dossier,
      CandidateFields fields, String reason);
  Future<void> studentState(
      String institution, StudentDossier dossier, String state, String reason);
  /// Departing from the decision of the jury takes a written reason.
  Future<void> registerYear(
      String institution, String studentId, String cohortId,
      {String? reason});
  Future<void> registrationState(String institution, String studentId,
      RegistrationSummary registration, String state, String reason);
}
