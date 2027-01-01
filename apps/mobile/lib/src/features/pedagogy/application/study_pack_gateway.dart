import '../domain/study_pack.dart';

abstract interface class StudyPackGateway {
  /// Null if no authenticated request can be made. An authoritative empty
  /// pack withdraws previously cached material. Temporary errors throw.
  Future<StudyPack?> fetch(String courseId);
}
