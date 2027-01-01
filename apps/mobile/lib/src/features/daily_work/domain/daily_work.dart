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

class MoneyOverview {
  const MoneyOverview(
      this.currency, this.asked, this.settled, this.received, this.before);
  final String currency;
  final int asked, settled, received, before;

  int get percent => asked == 0 ? 0 : settled * 100 ~/ asked;
}

/// The key figures of the whole institution.
class Overview {
  const Overview(
      {required this.students,
      required this.registered,
      this.lastYear,
      required this.applications,
      required this.admitted,
      required this.courses,
      required this.teachers,
      this.money});
  final int students, registered, applications, admitted, courses, teachers;
  final int? lastYear;

  /// Null when the member may not see the finances.
  final List<MoneyOverview>? money;
}

class CourseToFollow {
  const CourseToFollow(this.offeringId, this.course,
      {this.cohort, this.teachers = const [], this.days = 0, this.lessons = 0});
  final String offeringId, course;
  final String? cohort;
  final List<String> teachers;
  final int days, lessons;
}

class CourseList {
  const CourseList(this.count, this.items);
  final int count;
  final List<CourseToFollow> items;
}

/// What a dean or an academic secretary follows in the courses.
class CoursesWork {
  const CoursesWork(
      this.withoutTeacher, this.marksAwaited, this.unwrittenLessons);
  final CourseList withoutTeacher, marksAwaited, unwrittenLessons;
}

enum JuryStep { members, evaluate, marks, vote, lock, minutes, publish }

class JuryInProgress {
  const JuryInProgress(this.id, this.name, this.step,
      {this.cohort,
      this.files = 0,
      this.filesToVote = 0,
      this.myVotes = 0,
      this.filesWaiting = 0});
  final String id, name;
  final String? cohort;
  final JuryStep step;
  final int files, filesToVote, myVotes, filesWaiting;
}

class OwnDrawer {
  const OwnDrawer(this.currency, this.openedAt, this.receipts, this.received);
  final String currency;
  final DateTime openedAt;
  final int receipts, received;
}

class ColleagueDrawer {
  const ColleagueDrawer(this.cashier, this.currency, this.openedAt,
      {this.closedAt, this.gap = 0, this.note});
  final String cashier, currency;
  final DateTime openedAt;
  final DateTime? closedAt;
  final int gap;
  final String? note;
}

typedef Amount = ({String currency, int minor});

class LateTotal {
  const LateTotal(this.currency, this.minor, this.byAge);
  final String currency;
  final int minor;

  /// Late by up to 30 days, 60, 90, and more.
  final List<int> byAge;
}

class LateStudent {
  const LateStudent(this.student, this.oldest, this.amounts);
  final WorkStudent student;
  final DateTime oldest;
  final List<Amount> amounts;
}

/// The cash office's day. What the member may not see is null.
class MoneyWork {
  const MoneyWork(
      {this.hasDrawer = false,
      this.drawer,
      this.openElsewhere = const [],
      this.gaps = const [],
      this.lateStudents = 0,
      this.lateTotals = const [],
      this.late = const [],
      this.withoutFees = 0,
      this.draftSchedules = 0,
      this.withoutAnswer = 0,
      this.inDisagreement = 0});

  /// May hold a drawer; `drawer` is null while it is closed.
  final bool hasDrawer;
  final OwnDrawer? drawer;
  final List<ColleagueDrawer> openElsewhere, gaps;
  final int lateStudents;
  final List<LateTotal> lateTotals;
  final List<LateStudent> late;
  final int withoutFees, draftSchedules, withoutAnswer, inDisagreement;
}

class DayOfWork {
  const DayOfWork(
      {this.overview,
      this.courses,
      this.juries,
      this.money,
      this.learning,
      this.teaching,
      this.admissions, this.requests, this.registrations, this.followUp});
  final Overview? overview;
  final CoursesWork? courses;
  final List<JuryInProgress>? juries;
  final MoneyWork? money;
  final LearningWork? learning;
  final TeachingWork? teaching;
  final AdmissionWork? admissions;
  final RequestQueue? requests;
  final RegistrationWork? registrations;
  final FollowUpWork? followUp;

  bool get isEmpty =>
      overview == null &&
      courses == null &&
      juries == null &&
      money == null &&
      learning == null &&
      teaching == null &&
      admissions == null &&
      requests == null &&
      registrations == null &&
      (followUp == null || followUp!.students == 0);

  static const permissions = {
    'analytics.reports',
    'courses.view_all',
    'jury.view',
    'finance.view',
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
