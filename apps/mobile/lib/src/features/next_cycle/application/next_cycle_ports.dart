import '../domain/next_cycle.dart';

abstract interface class NextCycleQueries {
  Future<NextCycleBoard> board(String institution);
}

abstract interface class NextCycleCommands {
  Future<EnteredCycle> enter(
      String institution, String entrance, List<String> students);
}
