/// Server-authoritative private projections. No persistent cache.
class AttendanceSessionView {
  const AttendanceSessionView(
      this.id, this.state, this.version, this.opens, this.closes);
  final String id, state;
  final int version;
  final DateTime opens, closes;
}

class AttendanceRecordView {
  const AttendanceRecordView(this.status, this.review, this.version);
  final String status, review;
  final int version;
}

class RosterStudent {
  const RosterStudent(this.id, this.name, this.matricule);
  final String id, name, matricule;
}

class AttendanceRow {
  const AttendanceRow(this.student, this.record);
  final RosterStudent student;
  final AttendanceRecordView? record;
}

class AbsenceView {
  const AbsenceView(this.id, this.studentId, this.reason, this.state,
      this.decisionReason, this.version);
  final String id, studentId, reason, state, decisionReason;
  final int version;
}

class AttendanceBoard {
  const AttendanceBoard(this.session, this.roster, this.record, this.absences);
  final AttendanceSessionView? session;
  final List<AttendanceRow> roster;
  final AttendanceRecordView? record;
  final List<AbsenceView> absences;
}

class GradebookView {
  const GradebookView(
      this.id, this.title, this.state, this.passPercent, this.version);
  final String id, title, state;
  final double passPercent;
  final int version;
}

class GradeComponentView {
  const GradeComponentView(this.id, this.title, this.kind, this.weight,
      this.maximum, this.assignmentId);
  final String id, title, kind;
  final double weight, maximum;
  final String? assignmentId;
  bool get supportsExam =>
      const {'exam', 'test', 'oral', 'practical'}.contains(kind);
}

class MarkView {
  const MarkView(this.componentId, this.studentId, this.score, this.state,
      this.attendance, this.note, this.version);
  final String componentId, studentId, state, attendance, note;
  final double? score;
  final int version;
}

class ExamView {
  const ExamView(this.id, this.componentId, this.title, this.kind, this.state,
      this.starts, this.ends, this.room, this.instructions, this.version);
  final String id, componentId, title, kind, state, room, instructions;
  final DateTime starts, ends;
  final int version;
}

class ResultView {
  const ResultView(this.percent, this.passed, this.complete, this.components);
  final double percent;
  final bool passed, complete;
  final List<String> components;
}

class GradebookBoard {
  const GradebookBoard(
      this.book, this.students, this.components, this.marks, this.exams,
      {this.result});
  final GradebookView? book;
  final List<RosterStudent> students;
  final List<GradeComponentView> components;
  final List<MarkView> marks;
  final List<ExamView> exams;
  final ResultView? result;
  MarkView? mark(String component, String student) {
    for (final m in marks) {
      if (m.componentId == component && m.studentId == student) return m;
    }
    return null;
  }
}
