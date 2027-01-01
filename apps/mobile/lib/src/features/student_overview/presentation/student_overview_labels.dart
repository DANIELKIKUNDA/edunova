import '../domain/student_overview.dart';

/// Plain words for the codes the server sends.
({String title, String effect}) attentionText(String code) => switch (code) {
      'registration_missing' => (
          title: 'Pas d’inscription pour l’année en cours',
          effect: 'Sans inscription, l’étudiant n’a ni cours ni examens.'
        ),
      'payment_overdue' => (
          title: 'Paiement en retard',
          effect: 'À rappeler. L’établissement n’a choisi aucun blocage.'
        ),
      'library_overdue' => (
          title: 'Livre de la bibliothèque non rendu',
          effect: 'À rappeler. L’établissement n’a choisi aucun blocage.'
        ),
      'payment_due' => (
          title: 'Solde à payer',
          effect: 'Échéance à venir. Rien n’est bloqué.'
        ),
      'request_waiting_for_student' => (
          title: 'Une demande attend l’étudiant',
          effect: 'La demande n’avance pas sans sa réponse.'
        ),
      _ when code.startsWith('student_') => (
          title: 'Dossier : ${studentStateLabel(code.substring(8))}',
          effect: 'Le dossier n’est pas actif : aucune nouvelle inscription.'
        ),
      _ => (title: 'Point à vérifier', effect: 'Ouvrez le dossier complet.')
    };

String attentionTitle(AttentionPoint point) => [
      if (point.code == 'placed')
        point.label ?? 'Blocage posé par le personnel'
      else
        attentionText(point.code).title,
      if (point.dueOn != null) 'avant le ${shortDate(point.dueOn!)}'
    ].join(' ');

String attentionEffect(AttentionPoint point) => point.blocks.isEmpty
    ? attentionText(point.code).effect
    : 'Bloque : ${point.blocks.map(blockedLabel).join(', ')}.';

String blockedLabel(String process) => switch (process) {
      'registration' => 'la réinscription',
      'marks' => 'ses résultats',
      'attestation' => 'les attestations',
      'library' => 'la bibliothèque',
      'transcript' => 'le relevé de cotes',
      'diploma' => 'le diplôme',
      'courses' => 'les cours',
      'exams' => 'les examens',
      _ => 'une démarche'
    };

String studentStateLabel(String state) => switch (state) {
      'active' => 'Actif',
      'suspended' => 'Suspendu',
      'withdrawn' => 'Parti',
      'graduated' => 'Diplômé',
      'enrolled' => 'Inscrit',
      'completed' => 'Terminé',
      'cancelled' => 'Annulé',
      'validated' => 'Validé',
      'failed' => 'Non validé',
      'exempted' => 'Dispensé',
      'submitted' => 'Reçue',
      'in_review' => 'En traitement',
      'action_required' => 'Réponse attendue',
      'approved' => 'Acceptée',
      'fulfilled' => 'Traitée',
      'rejected' => 'Refusée',
      'archived' => 'Archivé',
      'issued' => 'Délivré',
      'revoked' => 'Annulé',
      _ => 'À vérifier'
    };

String studentEventLabel(String kind) => switch (kind) {
      'matriculated' => 'Première inscription',
      'listed' => 'Inscription depuis une liste',
      'academic_year_registered' => 'Réinscription',
      'year_advance' => 'Passage à l’année suivante',
      'year_advance_with_debts' => 'Passage avec dettes',
      'year_repeat' => 'Année reprise',
      'graduated' => 'Grade conféré',
      'degree_withdrawn' => 'Grade retiré',
      'cycle_started' => 'Nouveau cycle',
      'identity_corrected' || 'identity_correction' => 'Correction d’identité',
      'state_changed' => 'Changement d’état du dossier',
      'registration_state_changed' => 'Changement d’état de l’inscription',
      _ => 'Événement administratif'
    };

String shortDate(String iso) {
  final date = DateTime.tryParse(iso)?.toLocal();
  if (date == null) return iso;
  String two(int n) => n.toString().padLeft(2, '0');
  return '${two(date.day)}/${two(date.month)}/${date.year}';
}

String plainNumber(double value) => value == value.roundToDouble()
    ? value.toStringAsFixed(0)
    : value.toStringAsFixed(1).replaceAll('.', ',');
