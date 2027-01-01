/// Read-only view of a student's file. The server decides which sections exist:
/// a section the reader may not see is absent, never merely hidden.
class StudentCard {
  const StudentCard(
      {required this.id,
      required this.name,
      required this.matricule,
      required this.state,
      this.cohort});
  final String id, name, matricule, state;
  final String? cohort;

  String get initials => name
      .split(' ')
      .where((word) => word.isNotEmpty)
      .take(2)
      .map((word) => word[0].toUpperCase())
      .join();
}

class StudentSearchResult {
  const StudentSearchResult(this.students, {this.truncated = false})
      : asked = true;
  const StudentSearchResult.notAsked()
      : students = const [],
        truncated = false,
        asked = false;
  final List<StudentCard> students;
  final bool truncated, asked;
}

class AttentionPoint {
  const AttentionPoint(this.code,
      {required this.blocking, this.label, this.dueOn, this.blocks = const []});
  final String code;
  final bool blocking;

  /// The reason a member of staff wrote, when the hold was set by hand.
  final String? label;
  final String? dueOn;
  final List<String> blocks;
}

class OverviewRegistration {
  const OverviewRegistration(this.state, {this.year, this.cohort});
  final String state;
  final String? year, cohort;
}

class OverviewCourse {
  const OverviewCourse(
      {required this.title,
      required this.semester,
      required this.state,
      this.credits,
      this.percent});
  final String title, state;
  final int? semester;
  final double? credits, percent;
}

class OverviewAcademics {
  const OverviewAcademics(this.earned, this.total, this.courses,
      {this.marksHidden = false});

  /// A hold keeps the student from reading their marks.
  final bool marksHidden;
  final double earned, total;
  final List<OverviewCourse> courses;
  double get ratio => total <= 0 ? 0 : (earned / total).clamp(0, 1).toDouble();
}

class OverviewBalance {
  const OverviewBalance(
      this.currency, this.charged, this.paid, this.remaining, this.overdue);
  final String currency;
  final int charged, paid, remaining, overdue;
}

class OverviewFinance {
  const OverviewFinance({required this.upToDate, this.balances});
  final bool upToDate;

  /// Null when the reader may know the status but not the amounts.
  final List<OverviewBalance>? balances;
}

class OverviewLine {
  const OverviewLine(this.kind, this.at, {this.title, this.state});
  final String kind;
  final String at;
  final String? title, state;
}

class StudentOverview {
  const StudentOverview(
      {required this.student,
      required this.attention,
      required this.registrations,
      this.phone,
      this.email,
      this.academics,
      this.attendancePercent,
      this.finance,
      this.requests,
      this.documents,
      this.history});
  final StudentCard student;
  final List<AttentionPoint> attention;
  final List<OverviewRegistration> registrations;
  final String? phone, email;
  final OverviewAcademics? academics;
  final int? attendancePercent;
  final OverviewFinance? finance;
  final List<OverviewLine>? requests, documents, history;
}

/// The server's minimum, checked before a request leaves the phone.
bool canSearchStudents(String text) => text.trim().length >= 2;
