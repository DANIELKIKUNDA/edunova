/// A promotion students leave or enter.
class YearCohort {
  const YearCohort(
      {required this.id,
      required this.name,
      required this.level,
      required this.programme,
      required this.year,
      required this.starts,
      this.hasCourses = true});
  final String id, name, level, programme, year;
  final DateTime starts;

  /// Its programme of courses is published.
  final bool hasCourses;
  String get label => '$name · $year';

  bool _sameLevel(YearCohort other) => _plain(level) == _plain(other.level);
  static String _plain(String text) =>
      text.toLowerCase().replaceAll(RegExp(r'[^a-z0-9]'), '');

  /// Where those who pass, or those who repeat, may go from here.
  List<YearCohort> destinations(List<YearCohort> all, {required bool repeat}) =>
      all
          .where((c) =>
              c.programme == programme &&
              c.hasCourses &&
              c.starts.isAfter(starts) &&
              c._sameLevel(this) == repeat)
          .toList(growable: false)
        ..sort((a, b) => a.starts.compareTo(b.starts));
}

class YearMoveLine {
  const YearMoveLine(
      {required this.name,
      required this.matricule,
      this.move,
      this.destination,
      this.problem});
  final String name, matricule;
  final String? move, destination, problem;
  bool get ready => move != null && problem == null;
}

class CheckedMoves {
  const CheckedMoves(this.agreed, this.lines);

  /// What was seen is what will be written: sent back with the decision.
  final String agreed;
  final List<YearMoveLine> lines;
  List<YearMoveLine> ready(String move) =>
      lines.where((l) => l.ready && l.move == move).toList(growable: false);
  List<YearMoveLine> get waiting =>
      lines.where((l) => !l.ready).toList(growable: false);
  int get readyCount => lines.where((l) => l.ready).length;
}

String moveProblem(String code) => switch (code) {
      'decision_missing' => 'le jury n’a pas encore tout décidé',
      'destination_missing' => 'choisissez sa promotion ci-dessus',
      'registration_held' => 'réinscription bloquée : voir son dossier',
      _ => 'dossier à vérifier',
    };
