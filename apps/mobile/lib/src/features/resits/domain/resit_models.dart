/// A course some students take again, as the office and its teacher see it.
class ResitCourseView {
  const ResitCourseView(
      {required this.id,
      required this.title,
      required this.version,
      required this.published,
      this.students = 0,
      this.filled = 0,
      this.starts,
      this.room});
  final String id, title;
  final int version, students, filled;
  final bool published;
  final DateTime? starts;
  final String? room;
}

class ResitSessionView {
  const ResitSessionView(
      {required this.name,
      required this.cohort,
      required this.kept,
      required this.passMark,
      this.courses = const []});
  final String name, cohort, kept;
  final double passMark;
  final List<ResitCourseView> courses;
}

class ResitLine {
  const ResitLine(
      {required this.id,
      required this.version,
      required this.name,
      required this.matricule,
      required this.first,
      this.obtained,
      this.absent = false,
      this.retained,
      this.passed});
  final String id, name, matricule;
  final int version;
  final double first;
  final double? obtained, retained;
  final bool absent;
  final bool? passed;
  bool get filled => absent || obtained != null;
}

class ResitSheet {
  const ResitSheet(
      {required this.session,
      required this.course,
      required this.lines,
      this.mayEnter = false,
      this.mayPlan = false,
      this.mayPublish = false});
  final ResitSessionView session;
  final ResitCourseView course;
  final List<ResitLine> lines;
  final bool mayEnter, mayPlan, mayPublish;
  int get waiting => lines.where((l) => !l.filled).length;
}

/// What a student sees: the date at once, the mark once published.
class MyResit {
  const MyResit(
      {required this.title,
      required this.session,
      required this.first,
      required this.published,
      this.starts,
      this.room,
      this.obtained,
      this.absent = false,
      this.retained,
      this.passed});
  final String title, session;
  final double first;
  final bool published, absent;
  final DateTime? starts;
  final String? room;
  final double? obtained, retained;
  final bool? passed;
}

class OwedCourse {
  const OwedCourse(this.title, this.credits, this.mark);
  final String title;
  final double credits, mark;
}

class OwedCourses {
  const OwedCourses(this.session, this.carried, this.courses);
  final String session;

  /// Moved on with these credits still to earn, instead of staying behind.
  final bool carried;
  final List<OwedCourse> courses;
}

class ResitHome {
  const ResitHome(
      {this.sessions = const [], this.mine = const [], this.owed = const []});
  final List<ResitSessionView> sessions;
  final List<MyResit> mine;
  final List<OwedCourses> owed;
}

String keptMarkLabel(String kept) => switch (kept) {
      'best' => 'la meilleure des deux cotes est gardée',
      'last' => 'la cote du rattrapage remplace la première',
      'capped' => 'la meilleure cote est gardée, sans dépasser la réussite',
      _ => 'règle de l’établissement',
    };

/// Marks are out of 20 and written the French way.
String twentieth(double mark) {
  final text = mark == mark.roundToDouble()
      ? '${mark.round()}'
      : mark.toStringAsFixed(2).replaceFirst(RegExp(r'0$'), '');
  return '${text.replaceAll('.', ',')}/20';
}
