/// The list an institution already keeps, as the server understood it.
class ListFile {
  const ListFile(this.name, this.bytes);
  final String name;
  final List<int> bytes;
}

class ListLine {
  const ListLine(
      {required this.number,
      required this.name,
      required this.state,
      this.matricule,
      this.promotion,
      this.problems = const []});

  /// As the spreadsheet shows it.
  final int number;
  final String name, state;
  final String? matricule, promotion;
  final List<String> problems;
}

class CheckedList {
  CheckedList(
      {required this.agreed, required this.lines, this.unused = const []});

  /// What was seen is what will be written: sent back with the decision.
  final String agreed;
  final List<ListLine> lines;

  /// Columns of the file that are not kept.
  final List<String> unused;

  List<ListLine> _in(String state) =>
      lines.where((x) => x.state == state).toList(growable: false);
  late final List<ListLine> news = _in('new'),
      known = _in('known'),
      wrong = _in('to_correct');
}

class EnrolledList {
  const EnrolledList(this.count, this.cohorts);
  final int count;
  final List<String> cohorts;
}

/// What someone holding a code sees before choosing a password.
class AccountToClaim {
  const AccountToClaim(this.openedBy, this.name);
  final String openedBy, name;
}

/// Easier to read aloud and to type: ABCD-EFGH-JKLM.
String readableCode(String code) => [
      for (var i = 0; i < code.length; i += 4)
        code.substring(i, i + 4 > code.length ? code.length : i + 4)
    ].join('-');

String lineProblem(String code) => switch (code) {
      'name_incomplete' => 'le nom ou le prénom manque',
      'name_too_long' => 'le nom est trop long',
      'birth_date_invalid' => 'la date de naissance n’est pas correcte',
      'phone_invalid' => 'le téléphone n’est pas correct',
      'email_invalid' => 'l’e-mail n’est pas correct',
      'matricule_too_long' => 'le matricule est trop long',
      'promotion_missing' => 'la promotion manque',
      'promotion_unknown' => 'cette promotion n’existe pas ici',
      'promotion_ambiguous' =>
        'plusieurs promotions ont ce niveau : écrivez le nom complet',
      'promotion_year_closed' => 'l’année de cette promotion est terminée',
      'promotion_without_programme' =>
        'cette promotion n’a pas encore de programme de cours',
      'matricule_of_someone_else' =>
        'ce matricule est celui d’un autre étudiant',
      'matricule_twice' => 'ce matricule est deux fois dans la liste',
      'person_twice' =>
        'ce nom est deux fois : ajoutez le matricule ou la date de naissance',
      'looks_enrolled' =>
        'cet étudiant semble déjà inscrit avec un autre matricule',
      _ => 'ligne à vérifier',
    };
