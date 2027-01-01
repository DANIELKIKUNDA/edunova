import 'dart:typed_data';

import '../domain/jury_models.dart';

abstract interface class JuryReadPort {
  Future<JuryHomeView> juryHome(String institution, {required bool student});
  Future<JuryBoard> juryBoard(String institution, String session);
  Future<JuryGrid> juryGrid(String institution, String session);

  /// [kind] is `grille` or `palmares`.
  Future<Uint8List> juryDocument(
    String institution,
    String session,
    String kind,
  );
}

abstract interface class JuryCommandPort {
  Future<void> createJury(
    String institution,
    JuryOption option,
    String name,
    double credits,
    int quorum,
    JuryRules rules,
  );

  /// Judges every student of the promotion with one reason.
  Future<void> evaluateWholeJury(
    String institution,
    String session,
    String reason,
  );

  /// Approves every file the member has not voted on yet.
  Future<void> adoptWholeJury(
    String institution,
    String session,
    String reason,
  );
  Future<void> appointJuryMember(
    String institution,
    String session,
    String account,
    String role,
    bool voting,
  );
  Future<void> evaluateJuryStudent(
    String institution,
    String session,
    String student,
    String reason,
  );
  Future<void> voteJury(
    String institution,
    String session,
    String student,
    String choice,
    String rationale,
  );
  Future<void> transitionJury(
    String institution,
    JurySessionView session,
    String action, {
    String? postponedBecause,
  });
  Future<void> generateJuryMinutes(String institution, String session);
}
