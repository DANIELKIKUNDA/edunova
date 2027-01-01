import 'dart:typed_data';

import '../domain/student_list.dart';

abstract interface class StudentListQueries {
  Future<Uint8List> template(String institution);

  /// Writes nothing. Without a promotion, each line must name its own.
  Future<CheckedList> check(String institution, ListFile file, String? cohort);
}

abstract interface class StudentListCommands {
  Future<EnrolledList> enrol(String institution, ListFile file, String? cohort,
      String agreed, bool leaveOutWrong);

  /// Slips to cut out. New codes replace those not used yet.
  Future<Uint8List> accessSlips(String institution, String cohort);
  Future<String> accessCode(String institution, String student);
}

abstract interface class AccountClaims {
  Future<AccountToClaim> preview(String code);
  Future<void> accept(String code, String login, String password);
}

class ClaimFailure implements Exception {
  const ClaimFailure(this.code);
  final String code;
  String get message => switch (code) {
        'account_claim_not_found' =>
          'Ce code n’existe pas ou a été remplacé. Demandez-en un nouveau à l’apparitorat.',
        'account_claim_expired' =>
          'Ce code n’est plus valable. Demandez-en un nouveau à l’apparitorat.',
        'account_claim_closed' =>
          'Ce code a déjà servi. Connectez-vous avec votre mot de passe.',
        'login_already_exists' =>
          'Ce numéro ou cet e-mail a déjà un compte EduNova. Utilisez-en un autre.',
        'login_invalid' =>
          'Écrivez un e-mail ou un numéro de téléphone correct.',
        'password_too_short' =>
          'Choisissez un mot de passe d’au moins 8 caractères.',
        'too_many_attempts' => 'Trop d’essais. Réessayez dans quelques minutes.',
        'network' => 'Connexion indisponible. Réessayez.',
        _ => 'Opération refusée. Vérifiez les informations.',
      };
}
