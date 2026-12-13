import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:edunova/src/core/network/api_client.dart';
import 'package:edunova/src/features/identity/application/session_store.dart';
import 'package:edunova/src/features/identity/domain/auth_session.dart';
import 'package:edunova/src/features/identity/infrastructure/api_identity_repository.dart';

class _MemoryStore implements SessionStore {
  _MemoryStore(this.session);
  AuthSession? session;
  @override
  Future<AuthSession?> read() async => session;
  @override
  Future<void> save(AuthSession value) async => session = value;
  @override
  Future<void> clear() async => session = null;
}

/// Plays the API's refresh rotation: every refresh token works exactly once.
class _RotatingRefreshApi implements HttpClientAdapter {
  int refreshCalls = 0;
  bool failNext = false;
  final _spent = <String>{};

  @override
  Future<ResponseBody> fetch(RequestOptions options, Stream<Uint8List>? requestStream, Future<void>? cancelFuture) async {
    if (!options.path.endsWith('/v1/identity/refresh')) {
      return ResponseBody.fromString('{}', 404);
    }
    refreshCalls++;
    // A slow mobile network: other callers notice the expiry meanwhile.
    await Future<void>.delayed(const Duration(milliseconds: 40));
    final token = Map<String, dynamic>.from(options.data as Map)['refresh_token'] as String;
    if (failNext) {
      failNext = false;
      return ResponseBody.fromString('{"detail":"unavailable"}', 503, headers: _json);
    }
    if (!_spent.add(token)) {
      // The real API revokes every session of the account at this point.
      return ResponseBody.fromString('{"detail":"refresh_token_reused"}', 401, headers: _json);
    }
    return ResponseBody.fromString(jsonEncode({
      'account_id': 'student-1',
      'display_name': 'Élève',
      'access_token': 'access-$refreshCalls',
      'refresh_token': 'refresh-$refreshCalls',
      'expires_in_seconds': 900,
    }), 200, headers: _json);
  }

  static const _json = {Headers.contentTypeHeader: [Headers.jsonContentType]};

  @override
  void close({bool force = false}) {}
}

AuthSession _expired() => AuthSession(
      accountId: 'student-1',
      displayName: 'Élève',
      accessToken: 'access-0',
      refreshToken: 'refresh-0',
      expiresAt: DateTime.now().toUtc().subtract(const Duration(minutes: 1)),
    );

void main() {
  late _RotatingRefreshApi api;
  late _MemoryStore store;
  late ApiIdentityRepository identity;

  setUp(() {
    api = _RotatingRefreshApi();
    store = _MemoryStore(_expired());
    final dio = Dio(BaseOptions(baseUrl: 'http://api.test'))..httpClientAdapter = api;
    identity = ApiIdentityRepository(api: ApiClient(dio: dio), store: store);
  });

  test('parallel refreshes at startup share one request and never reuse a token', () async {
    final sessions = await Future.wait(List.generate(5, (_) => identity.refresh()));
    expect(api.refreshCalls, 1);
    expect(sessions.map((s) => s.accessToken).toSet(), {'access-1'});
    expect(store.session?.refreshToken, 'refresh-1');
  });

  test('a caller that saw the old session after the refresh finished gets the new one', () async {
    final first = await identity.refresh();
    final again = await identity.refresh();
    expect(api.refreshCalls, 1);
    expect(again.accessToken, first.accessToken);
  });

  test('a failed refresh does not block the next attempt', () async {
    api.failNext = true;
    await expectLater(identity.refresh(), throwsA(isA<DioException>()));
    final session = await identity.refresh();
    expect(api.refreshCalls, 2);
    expect(session.accessToken, 'access-2');
  });

  test('an access token about to expire is refreshed before use', () {
    final almost = AuthSession(
      accountId: 'student-1',
      displayName: 'Élève',
      accessToken: 'a',
      refreshToken: 'r',
      expiresAt: DateTime.now().toUtc().add(const Duration(seconds: 5)),
    );
    expect(almost.accessExpired, isTrue);
  });
}
