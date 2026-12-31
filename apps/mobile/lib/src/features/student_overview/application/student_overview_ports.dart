import '../domain/student_overview.dart';

/// Reads only: changing a file stays in the contexts that own each part.
abstract interface class StudentOverviewReadPort {
  Future<StudentSearchResult> search(String institution, String text);
  Future<StudentOverview> overview(String institution, String student);
  Future<StudentOverview> mine(String institution);
}
