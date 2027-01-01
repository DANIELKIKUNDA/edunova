import '../domain/resit_models.dart';

abstract interface class ResitQueries {
  Future<ResitHome> home(String institution, {required bool student});
  Future<ResitSheet> sheet(String institution, String course);
}

abstract interface class ResitCommands {
  /// One sheet per course, from the official decisions of a jury.
  Future<void> open(String institution, String jury, String name, String kept);
  Future<void> plan(String institution, ResitCourseView course, DateTime starts,
      String room);

  /// Without a mark, the student was absent.
  Future<void> mark(
      String institution, String course, ResitLine line, double? obtained);
  Future<void> publish(String institution, ResitCourseView course);
}
