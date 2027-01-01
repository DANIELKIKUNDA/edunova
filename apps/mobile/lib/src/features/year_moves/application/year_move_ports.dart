import '../domain/year_move.dart';

abstract interface class YearMoveQueries {
  Future<List<YearCohort>> cohorts(String institution);

  /// Writes nothing.
  Future<CheckedMoves> check(
      String institution, String origin, String? upper, String? same);
}

abstract interface class YearMoveCommands {
  Future<int> apply(String institution, String origin, String? upper,
      String? same, String agreed);
}
