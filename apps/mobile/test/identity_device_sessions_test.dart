import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:edunova/src/core/network/api_client.dart';
import 'package:edunova/src/features/identity/application/session_store.dart';
import 'package:edunova/src/features/identity/domain/auth_session.dart';
import 'package:edunova/src/features/identity/infrastructure/api_identity_repository.dart';

class _Store implements SessionStore {
  AuthSession? session = AuthSession(
    accountId: 'synthetic-auditor',
    displayName: 'Auditeur fictif',
    accessToken: 'synthetic-access',
    refreshToken: 'synthetic-refresh',
    expiresAt: DateTime.now().toUtc().add(const Duration(hours: 1)),
  );
  @override
  Future<AuthSession?> read() async => session;
  @override
  Future<void> save(AuthSession value) async => session = value;
  @override
  Future<void> clear() async => session = null;
}

void main() {
  test('non-expiring server sessions are listed and logout-all still works',
      () async {
    final store = _Store();
    final dio = Dio(BaseOptions(baseUrl: 'https://synthetic.example.test'));
    addTearDown(dio.close);
    final calls = <String>[];
    dio.interceptors.add(InterceptorsWrapper(onRequest: (options, handler) {
      expect(options.headers['Authorization'], 'Bearer synthetic-access');
      calls.add('${options.method} ${options.path}');
      handler.resolve(Response(
        requestOptions: options,
        statusCode: 200,
        data: options.method == 'GET'
            ? [
                {
                  'id': 'session-1',
                  'device_name': 'Android',
                  'created_at': '2026-12-28T07:00:00Z',
                  'expires_at': null,
                  'active': true
                },
                {
                  'id': 'session-2',
                  'device_name': 'Ancien',
                  'created_at': '2026-11-01T00:00:00Z',
                  'expires_at': '2026-12-01T00:00:00Z',
                  'active': false
                },
                {
                  'id': 'session-3',
                  'device_name': 'Révoqué',
                  'created_at': '2026-12-28T07:00:00Z',
                  'expires_at': null,
                  'active': false
                },
              ]
            : {'sessions_revoked': 1},
      ));
    }));
    final repository =
        ApiIdentityRepository(api: ApiClient(dio: dio), store: store);
    final rows = await repository.listSessions();
    expect(rows.length, 3);
    expect(rows[0].expiresAt, isNull);
    expect(rows[0].active, isTrue);
    expect(rows[1].expiresAt, DateTime.utc(2026, 12, 1));
    expect(rows[1].active, isFalse);
    expect(rows[2].expiresAt, isNull);
    expect(rows[2].active, isFalse);
    await repository.logoutAll();
    expect(
        calls, ['GET /v1/identity/sessions', 'POST /v1/identity/logout-all']);
    expect(await store.read(), isNull);
  });
}
