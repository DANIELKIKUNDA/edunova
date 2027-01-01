import '../domain/teaching_models.dart';

abstract interface class TeachingReadPort {
  Future<List<TeachingOffering>> offerings(String institution);
  Future<TeachingCatalog> catalog(String institution);
  Future<TeachingBoard> board(String institution, String offering,
      {required bool administrator});
}

abstract interface class TeachingCommandPort {
  Future<void> createCourse(String institution, String code, String title);
  Future<void> createOffering(String institution, String course, String cohort,
      String period, String label);
  Future<void> bind(String institution, String offering, String course);
  Future<void> assign(String institution, String offering, String teacher);
  Future<void> publish(String institution, TeachingOffering offering);
  Future<void> plan(String institution, String offering, String title,
      DateTime starts, DateTime ends);
  Future<void> complete(
      String institution, TeachingLesson lesson, String summary);
  Future<void> cancel(String institution, TeachingLesson lesson);
  Future<void> createSyllabus(
      String institution, String offering, String title, String overview);
  Future<void> addTopic(String institution, TeachingSyllabus syllabus,
      String title, String description, int minutes);
  Future<void> approve(String institution, TeachingSyllabus syllabus);
  Future<void> progress(String institution, TeachingTopic topic, String state);
}

class TeachingFailure implements Exception {
  const TeachingFailure(this.code);
  final String code;
}
