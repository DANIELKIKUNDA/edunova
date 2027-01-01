import 'package:shared_preferences/shared_preferences.dart';

import '../../identity/application/session_store.dart';
import '../../identity/infrastructure/secure_session_store.dart';

/// Account-keyed navigation preference, NOT an authorization decision.
///
/// The only effect is choosing the Campus *selector* instead of the student's
/// onboarding form when no personal profile exists. Institutional membership
/// and all operations are still verified by the server on that route.
class CampusLaunchPreference {
  const CampusLaunchPreference({
    required this.sessions,
    this.preferences = SharedPreferences.getInstance,
    this.sessionRevision = _currentRevision,
  });

  final SessionStore sessions;
  final Future<SharedPreferences> Function() preferences;
  final int Function() sessionRevision;

  static int _currentRevision() => SecureSessionStore.sessionRevision;
  static String _key(String accountId) =>
      'edunova.launch.campus.${Uri.encodeComponent(accountId)}';

  /// A missing or unreadable preference never unlocks anything or blocks
  /// normal student onboarding. No remote request is needed.
  Future<bool> prefersCampus() async {
    try {
      final revision = sessionRevision();
      final before = await sessions.read();
      if (before == null ||
          before.accountId.isEmpty ||
          revision != sessionRevision()) {
        return false;
      }
      final store = await preferences();
      final preferred = store.getBool(_key(before.accountId)) ?? false;
      final after = await sessions.read();
      return preferred &&
          after?.accountId == before.accountId &&
          revision == sessionRevision();
    } catch (_) {
      return false;
    }
  }

  /// Called by an explicit user choice. Returns whether the same authenticated
  /// account is still present. Storage failure is not a navigation blocker:
  /// the user can choose Campus again after restart.
  Future<bool> chooseCampus() async {
    try {
      final revision = sessionRevision();
      final before = await sessions.read();
      if (before == null ||
          before.accountId.isEmpty ||
          revision != sessionRevision()) {
        return false;
      }
      try {
        final store = await preferences();
        final current = await sessions.read();
        if (current?.accountId != before.accountId ||
            revision != sessionRevision()) {
          return false;
        }
        await store.setBool(_key(before.accountId), true);
      } catch (_) {
        // This is a best-effort display preference, never an entitlement.
      }
      final after = await sessions.read();
      return after?.accountId == before.accountId &&
          revision == sessionRevision();
    } catch (_) {
      return false;
    }
  }
}
