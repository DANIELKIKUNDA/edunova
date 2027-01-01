/// A promotion where a programme begins.
class Entrance {
  const Entrance(
      {required this.id,
      required this.name,
      required this.year,
      required this.programme});
  final String id, name, year, programme;
  String get label => '$name · $year';
}

/// Somebody who holds one of our degrees and is not studying here any more.
class Graduate {
  const Graduate(
      {required this.id,
      required this.name,
      required this.matricule,
      required this.title,
      required this.on,
      this.honour});
  final String id, name, matricule, title, on;
  final String? honour;

  bool matches(String text) => '$name $matricule $title'
      .toLowerCase()
      .contains(text.trim().toLowerCase());
}

class NextCycleBoard {
  const NextCycleBoard(this.entrances, this.graduates);
  final List<Entrance> entrances;
  final List<Graduate> graduates;
}

class EnteredCycle {
  const EnteredCycle(this.count, this.held);
  final int count;

  /// Those a hold stopped, by name.
  final List<String> held;
}
