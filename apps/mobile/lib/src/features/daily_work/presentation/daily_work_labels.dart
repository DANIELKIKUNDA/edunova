import '../domain/daily_work.dart';

String requestKindLabel(String kind) => switch (kind) {
      'attestation' => 'Attestation',
      'transcript' => 'Relevé de cotes',
      'diploma' => 'Diplôme',
      'certificate' => 'Certificat',
      'duplicate' => 'Duplicata',
      'admin_correction' => 'Correction du dossier',
      'appeal' => 'Recours',
      _ => 'Autre demande'
    };

String requestStepLabel(RequestStep step) => switch (step) {
      RequestStep.fresh => 'Nouvelle',
      RequestStep.inReview => 'En traitement',
      RequestStep.waitingStudent => 'Attend l’étudiant',
      RequestStep.toPrepare => 'Acceptée, à terminer',
    };

String contactReasonLabel(String category) => switch (category) {
      'academic' => 'Cotes',
      'attendance' => 'Présences',
      'engagement' => 'Participation',
      'wellbeing' => 'Bien-être',
      _ => 'À suivre'
    };

String counted(int count, String one, String many) =>
    count <= 1 ? one : many;

/// « Aujourd’hui », « Demain », or the day of the week and its date.
String dayLabel(DateTime date, DateTime now) {
  final day = date.toLocal(), today = now.toLocal();
  final distance = DateTime.utc(day.year, day.month, day.day)
      .difference(DateTime.utc(today.year, today.month, today.day))
      .inDays;
  const names = [
    'Lundi',
    'Mardi',
    'Mercredi',
    'Jeudi',
    'Vendredi',
    'Samedi',
    'Dimanche'
  ];
  String two(int n) => n.toString().padLeft(2, '0');
  return switch (distance) {
    0 => 'Aujourd’hui',
    1 => 'Demain',
    _ => '${names[day.weekday - 1]} ${two(day.day)}/${two(day.month)}'
  };
}

String hourLabel(DateTime date) {
  final hour = date.toLocal();
  return '${hour.hour.toString().padLeft(2, '0')}:${hour.minute.toString().padLeft(2, '0')}';
}

String juryStepLabel(JuryStep step) => switch (step) {
      JuryStep.members => 'Membres du jury à compléter',
      JuryStep.evaluate => 'Résultats à calculer',
      JuryStep.marks => 'Le jury attend les cotes',
      JuryStep.vote => 'Vote en cours',
      JuryStep.lock => 'Votes terminés, délibération à verrouiller',
      JuryStep.minutes => 'Procès-verbal à rédiger',
      JuryStep.publish => 'Décisions à publier',
    };

/// « · depuis 3 jours » once something has waited at least a day.
String waitingLabel(String since, DateTime now) {
  final start = DateTime.tryParse(since);
  final days = start == null ? 0 : now.difference(start).inDays;
  return days < 1 ? '' : ' · depuis $days ${counted(days, 'jour', 'jours')}';
}
