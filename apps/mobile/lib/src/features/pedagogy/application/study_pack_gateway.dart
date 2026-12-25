import '../domain/study_pack.dart';

abstract interface class StudyPackGateway {
  /// Null when the student is signed out or the team has published nothing yet.
  Future<StudyPack?> fetch(String courseId);
}
