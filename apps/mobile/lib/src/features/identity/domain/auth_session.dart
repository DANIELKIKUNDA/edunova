class AuthSession {
  const AuthSession({
    required this.accountId,
    required this.displayName,
    required this.accessToken,
    required this.refreshToken,
    required this.expiresAt,
  });

  final String accountId;
  final String displayName;
  final String accessToken;
  final String refreshToken;
  final DateTime expiresAt;

  /// Refresh slightly before the server-side expiry, so a request sent on a
  /// slow mobile network does not arrive with an access token that just died.
  static const expiryMargin = Duration(seconds: 30);

  bool get accessExpired => !expiresAt.isAfter(DateTime.now().toUtc().add(expiryMargin));
}

class DeviceSession {
  const DeviceSession({required this.id, required this.createdAt, required this.expiresAt, required this.active, this.deviceName});
  final String id;
  final String? deviceName;
  final DateTime createdAt;
  /// The refresh session may deliberately have no expiry date. Its active
  /// status is authoritative on the server, not inferred from this timestamp.
  final DateTime? expiresAt;
  final bool active;
}
