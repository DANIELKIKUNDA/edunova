import '../domain/jury_models.dart';

abstract interface class JuryReadPort {
  Future<JuryHomeView> juryHome(String institution, {required bool student});
  Future<JuryBoard> juryBoard(String institution, String session);
}

abstract interface class JuryCommandPort {
  Future<void> createJury(
    String institution,
    JuryOption option,
    String name,
    double credits,
    int quorum,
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
    String action,
  );
  Future<void> generateJuryMinutes(String institution, String session);
}
