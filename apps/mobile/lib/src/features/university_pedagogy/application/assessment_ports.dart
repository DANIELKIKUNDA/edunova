import '../domain/assessment_models.dart';
import '../domain/teaching_models.dart';

abstract interface class AttendanceReadPort {
  Future<AttendanceBoard> attendance(String institution, String lesson);
  Future<String> code(String institution, String session);
}

abstract interface class AttendanceCommandPort {
  Future<void> createAttendance(String institution, String lesson);
  Future<void> transitionAttendance(
      String institution, AttendanceSessionView session, bool open);
  Future<void> bindInstallation(String institution);
  Future<void> scanAttendance(String institution, String session, String token);
  Future<void> reviewAttendance(String institution, String session,
      AttendanceRow record, String status, String decision, String reason);
  Future<void> submitAbsence(String institution, String session, String reason);
  Future<void> decideAbsence(
      String institution, AbsenceView absence, String decision, String reason);
}

abstract interface class AssessmentReadPort {
  Future<GradebookBoard> gradebook(String institution, String offering,
      {required bool student});
  Future<List<TeachingChoice>> assignments(String institution, String offering);
}

abstract interface class AssessmentCommandPort {
  Future<void> createBook(
      String institution, String offering, String title, double passPercent);
  Future<void> addComponent(String institution, String book, String title,
      String kind, double weight, double maxScore, String? assignment);
  Future<void> transitionBook(
      String institution, GradebookView book, String action,
      {String? reason});
  Future<void> mark(
      String institution,
      String book,
      GradeComponentView component,
      RosterStudent student,
      MarkView? previous,
      double? score,
      String attendance,
      String note,
      bool validated);
  Future<void> importAssignment(
      String institution, String book, String component);
  Future<void> scheduleExam(
      String institution,
      String book,
      String component,
      String kind,
      DateTime starts,
      DateTime ends,
      String room,
      String instructions);
  Future<void> transitionExam(
      String institution, ExamView exam, String target, String reason);
}
