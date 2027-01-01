export '../../../shared/files/list_file.dart';

/// One mark of the list, beside what the gradebook says today.
class MarkEntry {
  const MarkEntry(
      {required this.number,
      required this.name,
      required this.state,
      this.component,
      this.mark,
      this.before,
      this.problem,
      this.lowered = false});

  /// As the spreadsheet shows it.
  final int number;
  final String name, state;
  final String? component, mark, before, problem;
  final bool lowered;
}

class CheckedMarks {
  CheckedMarks(
      {required this.agreed,
      required this.entries,
      this.components = const [],
      this.unused = const [],
      this.withoutMark = const []});

  /// What was seen is what will be written: sent back with the decision.
  final String agreed;
  final List<MarkEntry> entries;
  final List<String> components, unused, withoutMark;

  List<MarkEntry> _in(String state) =>
      entries.where((x) => x.state == state).toList(growable: false);
  late final List<MarkEntry> news = _in('new'),
      changed = _in('changed'),
      same = _in('same'),
      wrong = _in('to_correct');
}

String markProblem(String code) => switch (code) {
      'student_unknown' => 'étudiant introuvable dans ce cours',
      'student_name_differs' => 'le matricule est celui d’une autre personne',
      'student_ambiguous' =>
        'plusieurs étudiants portent ce nom : ajoutez le matricule',
      'student_twice' => 'cet étudiant est deux fois dans la liste',
      'student_not_eligible' => 'ce cours n’attend pas de cote pour lui',
      'mark_unreadable' => 'cote illisible',
      'mark_out_of_scale' => 'cote hors du maximum',
      'excuse_on_screen' =>
        'dispense ou absence justifiée : à noter dans le carnet, avec son motif',
      _ => 'ligne à vérifier',
    };
