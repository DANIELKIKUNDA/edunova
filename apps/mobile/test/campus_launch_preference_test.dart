import 'dart:async';

import 'package:edunova/src/features/identity/application/session_store.dart';
import 'package:edunova/src/features/identity/domain/auth_session.dart';
import 'package:edunova/src/features/onboarding/infrastructure/campus_launch_preference.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

class _Store implements SessionStore {
  AuthSession? session = _session('account-a');
  @override
  Future<AuthSession?> read() async => session;
  @override
  Future<void> save(AuthSession session) async => this.session = session;
  @override
  Future<void> clear() async => session = null;
}

AuthSession _session(String account) => AuthSession(
      accountId: account,
      displayName: 'Compte fictif',
      accessToken: 'fake',
      refreshToken: 'fake',
      expiresAt: DateTime.now().add(const Duration(hours: 1)),
    );

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(() => SharedPreferences.setMockInitialValues({}));

  test('Campus choice persists only as the same account’s startup preference',
      () async {
    final sessions = _Store();
    final choice = CampusLaunchPreference(sessions: sessions);
    expect(await choice.prefersCampus(), isFalse);
    expect(await choice.chooseCampus(), isTrue);
    expect(await CampusLaunchPreference(sessions: sessions).prefersCampus(),
        isTrue);
    sessions.session = _session('account-b');
    expect(await choice.prefersCampus(), isFalse);
    sessions.session = null;
    expect(await choice.chooseCampus(), isFalse);
    expect(await choice.prefersCampus(), isFalse);
    sessions.session = _session('account-a');
    expect(await choice.prefersCampus(), isTrue);
  });

  test(
      'session generation change while choosing campus does not open the route',
      () async {
    final sessions = _Store();
    var revision = 0;
    final delay = Completer<SharedPreferences>();
    final choice = CampusLaunchPreference(
      sessions: sessions,
      preferences: () => delay.future,
      sessionRevision: () => revision,
    );
    final current = choice.chooseCampus();
    await Future<void>.delayed(Duration.zero);
    revision += 2;
    delay.complete(await SharedPreferences.getInstance());
    expect(await current, isFalse);
    expect(await choice.prefersCampus(), isFalse);
  });

  test(
      'preference storage failure does not block an authenticated Campus choice',
      () async {
    final choice = CampusLaunchPreference(
      sessions: _Store(),
      preferences: () async => throw StateError('local preference unavailable'),
    );
    expect(await choice.prefersCampus(), isFalse);
    expect(await choice.chooseCampus(), isTrue);
  });
}
