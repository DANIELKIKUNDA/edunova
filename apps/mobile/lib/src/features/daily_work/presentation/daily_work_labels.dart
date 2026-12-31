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
