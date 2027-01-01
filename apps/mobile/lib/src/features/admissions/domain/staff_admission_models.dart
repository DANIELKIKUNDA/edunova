import 'dart:typed_data';
import 'admission_models.dart';

class CurriculumChoice {
  const CurriculumChoice(this.id, this.programId, this.yearId, this.label);
  final String id, programId, yearId, label;
}

class CohortChoice {
  const CohortChoice(this.id, this.programId, this.yearId, this.label);
  final String id, programId, yearId, label;
}

class StaffChoice {
  const StaffChoice(this.id, this.label, this.role);
  final String id, label, role;
}

class CampaignDraft {
  const CampaignDraft(
      {required this.curriculum,
      required this.slug,
      required this.title,
      required this.opensAt,
      required this.closesAt,
      this.capacity,
      this.summary = '',
      this.instructions = '',
      this.feeMinor = 0,
      this.currency = 'USD',
      this.studyMode = 'on_campus',
      this.contactEmail,
      this.campusLabel,
      this.intakeLabel,
      this.eligibilitySummary});
  final CurriculumChoice curriculum;
  final String slug, title, opensAt, closesAt, summary, instructions;
  final int? capacity;
  final int feeMinor;
  final String currency, studyMode;
  final String? contactEmail, campusLabel, intakeLabel, eligibilitySummary;
}

class CampaignValidation {
  const CampaignValidation(this.publishable, this.issues);
  final bool publishable;
  final List<String> issues;
}

class CommitteeCase {
  const CommitteeCase(this.reviewId, this.name, this.state);
  final String reviewId, name, state;
}

class CommitteeCardData {
  const CommitteeCardData(this.id, this.name, this.campaignTitle, this.quorum,
      this.canVote, this.cases);
  final String id, name, campaignTitle;
  final int quorum;
  final bool canVote;
  final List<CommitteeCase> cases;
}

class CommitteeTally {
  const CommitteeTally(this.votes, this.quorum, this.met, this.counts);
  final int votes, quorum;
  final bool met;
  final Map<String, int> counts;
}

class ReviewEvent {
  const ReviewEvent(this.kind, this.state, this.at, this.note);
  final String kind, at;
  final String? state, note;
}

class PrivateDocument {
  const PrivateDocument(this.name, this.mime, this.bytes);
  final String name, mime;
  final Uint8List bytes;
}

class StudentSummary {
  const StudentSummary(
      {required this.id,
      required this.matricule,
      required this.givenNames,
      required this.familyName,
      required this.state,
      required this.programId,
      required this.cohortId});
  final String id,
      matricule,
      givenNames,
      familyName,
      state,
      programId,
      cohortId;
  String get fullName => '$familyName $givenNames';
}

class RegistrationSummary {
  const RegistrationSummary(this.id, this.yearId, this.cohortId, this.state,
      this.version, this.at, this.allowed,
      {this.yearName, this.cohortName, this.cohortLevel, this.cycle = 1});

  /// 1 for the first programme followed here, 2 for the next.
  final int cycle;
  final String id, yearId, cohortId, state, at;
  final String? yearName, cohortName, cohortLevel;
  final int version;
  final List<String> allowed;
}

class RegisteredCourse {
  const RegisteredCourse(
      this.registrationId, this.title, this.semester, this.state);
  final String registrationId, title, state;
  final int semester;
}

class StudentDossier {
  const StudentDossier(
      this.student,
      this.version,
      this.birthDate,
      this.nationality,
      this.email,
      this.phone,
      this.registrations,
      this.courses,
      this.events,
      this.history,
      this.allowed,
      {this.awaitsOwner = false});

  /// The account was opened by the institution; the student has not taken it yet.
  final bool awaitsOwner;
  final StudentSummary student;
  final int version;
  final String? birthDate, nationality, email, phone;
  final List<RegistrationSummary> registrations;
  final List<RegisteredCourse> courses;
  final List<ReviewEvent> events, history;
  final List<String> allowed;
}

class ReviewWork {
  const ReviewWork(this.detail, this.timeline, this.assignees);
  final AdmissionReviewDetail detail;
  final List<ReviewEvent> timeline;
  final List<StaffChoice> assignees;
}
