/// A promotion that ends its programme.
class EndingCohort {
  const EndingCohort(
      {required this.id,
      required this.name,
      required this.year,
      required this.programme,
      this.lastTitle});
  final String id, name, year, programme;

  /// The title given last time to this programme.
  final String? lastTitle;
  String get label => '$name · $year';
}

enum DegreeGrade {
  bachelor('Licence'),
  master('Master'),
  doctorate('Doctorat'),
  other('Autre titre');

  const DegreeGrade(this.label);
  final String label;
  String titleFor(String programme) =>
      this == other ? programme : '$label en $programme';
}

/// What the institution grants, and what it asks for.
class DegreeTerms {
  const DegreeTerms(
      {required this.cohort,
      required this.grade,
      required this.title,
      required this.credits,
      required this.wholeProgramme,
      required this.on});
  final String cohort, title;
  final DegreeGrade grade;
  final double credits;

  /// The honour comes from every year, not only from the last one.
  final bool wholeProgramme;
  final DateTime on;
}

class GraduateLine {
  const GraduateLine(
      {required this.id,
      required this.name,
      required this.matricule,
      required this.credits,
      this.recognised = 0,
      this.missing = const [],
      this.average,
      this.honour,
      this.problem});
  final String id, name, matricule;
  final double credits, recognised;
  final List<String> missing;
  final double? average;
  final String? honour, problem;
  bool get ready => problem == null;
}

class CheckedGraduates {
  const CheckedGraduates(this.agreed, this.lines);

  /// What was seen is what will be written: sent back with the decision.
  final String agreed;
  final List<GraduateLine> lines;
  List<GraduateLine> get ready =>
      lines.where((l) => l.ready).toList(growable: false);
  List<GraduateLine> get waiting =>
      lines.where((l) => !l.ready).toList(growable: false);
  List<GraduateLine> get shortOfCredits => lines
      .where((l) => l.problem == 'credits_missing')
      .toList(growable: false);
}

/// One line of the register.
class Degree {
  const Degree(
      {required this.id,
      required this.number,
      required this.name,
      required this.matricule,
      required this.title,
      required this.on,
      this.honour,
      this.diploma,
      this.stands = true,
      this.reason});
  final String id, number, name, matricule, title, on;
  final String? honour, diploma, reason;
  final bool stands;
}

class GraduationBoard {
  const GraduationBoard(this.cohorts, this.usualCredits, this.register);
  final List<EndingCohort> cohorts;
  final Map<DegreeGrade, double> usualCredits;
  final List<Degree> register;
  List<Degree> get withoutDiploma => register
      .where((d) => d.stands && d.diploma == null)
      .toList(growable: false);
  List<Degree> get withDiploma => register
      .where((d) => d.stands && d.diploma != null)
      .toList(growable: false);
}

String graduateProblem(GraduateLine line) => switch (line.problem) {
      'decision_missing' => 'le jury de la dernière année n’a pas tout décidé',
      'year_to_repeat' => 'le jury demande de reprendre l’année',
      'courses_missing' => 'reste à réussir : ${line.missing.join(', ')}',
      'credits_missing' => '${creditsText(line.credits)} acquis, pas assez',
      _ => 'dossier à vérifier',
    };

String creditsText(double value) {
  final number = value == value.roundToDouble()
      ? value.toStringAsFixed(0)
      : value.toStringAsFixed(1).replaceAll('.', ',');
  return '$number crédits';
}

String dayText(String iso) => iso.split('T').first.split('-').reversed.join('/');
