import '../domain/invitation.dart';

abstract interface class InvitationReadPort {
  Future<InvitationBoard> board(String institution);
  Future<InvitationPreview> preview(String code);
}

abstract interface class InvitationCommandPort {
  Future<List<SentInvitation>> invite(
      String institution, List<String> contacts, String role, String? unitId);
  Future<void> cancel(String institution, PendingInvitation invitation);

  /// The institution joined.
  Future<String> accept(String code);
}

/// Keeps the code of an invitation link while the person signs in.
abstract interface class WaitingCode {
  Future<String?> read();
  Future<void> keep(String code);
  Future<void> forget();
}
