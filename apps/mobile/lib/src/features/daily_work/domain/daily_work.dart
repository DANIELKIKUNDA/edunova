import '../../student_overview/domain/student_overview.dart';

/// The work waiting for a member. A subject they may not treat is absent.
class WorkStudent {
  const WorkStudent(this.id, this.name, {this.matricule, this.cohort});
  final String id, name;
  final String? matricule, cohort;
}

enum RequestStep { fresh, inReview, waitingStudent, toPrepare }

class DeskRequest {
  const DeskRequest(
      {required this.id,
      required this.kind,
      required this.subject,
      required this.step,
      required this.version,
      required this.createdAt,
      this.details = '',
      this.note,
      this.student});
  final String id, kind, subject, details, createdAt;
  final RequestStep step;
  final int version;
  final String? note;
  final WorkStudent? student;

  /// A request ends with an official document, or with a simple answer.
  bool get endsWithDocument =>
      const {'attestation', 'transcript', 'diploma', 'certificate'}
          .contains(kind);

  /// A duplicate must name the document it replaces: not possible here yet.
  bool get endsWithAnswer =>
      const {'admin_correction', 'appeal', 'other'}.contains(kind);
}

class RequestCounts {
  const RequestCounts(
      {this.fresh = 0,
      this.inReview = 0,
      this.waitingStudent = 0,
      this.toPrepare = 0});
  final int fresh, inReview, waitingStudent, toPrepare;

  /// What the staff can move forward without waiting for anybody.
  int get toTreat => fresh + inReview + toPrepare;
  int of(RequestStep step) => switch (step) {
        RequestStep.fresh => fresh,
        RequestStep.inReview => inReview,
        RequestStep.waitingStudent => waitingStudent,
        RequestStep.toPrepare => toPrepare,
      };
}

class RequestQueue {
  const RequestQueue(this.counts, this.items);
  final RequestCounts counts;
  final List<DeskRequest> items;
}

class AdmissionWork {
  const AdmissionWork(this.toCheck, this.toDecide, this.oldestDays);
  final int toCheck, toDecide;
  final int? oldestDays;
}

class CohortRegistrations {
  const CohortRegistrations(this.name, this.students, this.registered);
  final String name;
  final int students, registered;
  double get ratio => students == 0 ? 1 : registered / students;
}

class RegistrationWork {
  const RegistrationWork(this.missing, this.cohorts);
  final int missing;
  final List<CohortRegistrations> cohorts;
}

class ContactStudent {
  const ContactStudent(this.student, this.category, this.reason,
      {this.urgent = false});
  final WorkStudent student;
  final String category, reason;
  final bool urgent;
}

class FollowUpWork {
  const FollowUpWork(this.students, this.items);
  final int students;
  final List<ContactStudent> items;
}

class Lesson {
  const Lesson(this.id, this.offeringId, this.course, this.title, this.starts,
      this.ends);
  final String id, offeringId, course, title;
  final DateTime starts, ends;
}

class CopiesToGrade {
  const CopiesToGrade(this.assignmentId, this.course, this.title, this.copies);
  final String assignmentId, course, title;
  final int copies;
}

class MarksToComplete {
  const MarksToComplete(this.offeringId, this.course, this.title, this.missing);
  final String offeringId, course, title;
  final int missing;
}

class AbsencesToDecide {
  const AbsencesToDecide(this.lessonId, this.course, this.requests);
  final String lessonId, course;
  final int requests;
}

/// A teacher's own courses. A list is null when the box behind it is unticked.
class TeachingWork {
  const TeachingWork(this.lessons,
      {this.reports, this.copies, this.marks, this.absences});
  final List<Lesson> lessons;
  final List<Lesson>? reports;
  final List<CopiesToGrade>? copies;
  final List<MarksToComplete>? marks;
  final List<AbsencesToDecide>? absences;
}

class WorkToHandIn {
  const WorkToHandIn(
      this.assignmentId, this.offeringId, this.course, this.title, this.due);
  final String assignmentId, offeringId, course, title;
  final DateTime due;
}

class ExamAhead {
  const ExamAhead(this.offeringId, this.course, this.title, this.starts,
      {this.room});
  final String offeringId, course, title;
  final DateTime starts;
  final String? room;
}

class NewResult {
  const NewResult(this.offeringId, this.course, this.percent);
  final String offeringId, course;
  final double percent;
}

/// A student's own day.
class LearningWork {
  const LearningWork(
      {this.lessons = const [],
      this.works = const [],
      this.exams = const [],
      this.results = const [],
      this.attention = const []});
  final List<Lesson> lessons;
  final List<WorkToHandIn> works;
  final List<ExamAhead> exams;
  final List<NewResult> results;
  final List<AttentionPoint> attention;
}

class DayOfWork {
  const DayOfWork(
      {this.learning,
      this.teaching,
      this.admissions, this.requests, this.registrations, this.followUp});
  final LearningWork? learning;
  final TeachingWork? teaching;
  final AdmissionWork? admissions;
  final RequestQueue? requests;
  final RegistrationWork? registrations;
  final FollowUpWork? followUp;

  bool get isEmpty =>
      learning == null &&
      teaching == null &&
      admissions == null &&
      requests == null &&
      registrations == null &&
      followUp == null;

  static const permissions = {
    'courses.logbook',
    'work.validate',
    'marks.enter',
    'attendance.absences_decide',
    'admissions.view',
    'requests.view',
    'records.view',
    'success.view'
  };
}
