import 'package:dio/dio.dart';
import 'package:edunova/src/core/network/api_client.dart';
import 'package:edunova/src/features/campus/application/load_campus_directory.dart';
import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_directory.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/infrastructure/api_campus_directory_reader.dart';
import 'package:edunova/src/features/campus/infrastructure/api_campus_workspace_reader.dart';
import 'package:edunova/src/features/campus_intelligence/infrastructure/campus_intelligence_gateway.dart';
import 'package:edunova/src/features/identity/application/identity_repository.dart';
import 'package:edunova/src/features/identity/domain/auth_session.dart';
import 'package:flutter_test/flutter_test.dart';

class _Identity implements IdentityRepository {
  @override
  Future<AuthSession?> currentSession() async => AuthSession(
        accountId: 'audit-account',
        displayName: 'Auditeur fictif',
        accessToken: 'audit-token',
        refreshToken: 'fake-refresh',
        expiresAt: DateTime.now().add(const Duration(hours: 1)),
      );
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  late LoadCampusDirectory query;
  late List<RequestOptions> requests;
  late String role;
  late int revision;
  late List<Map<String, dynamic>> members;
  late bool revokedAfterRead;
  setUp(() {
    requests = [];
    role = 'auditor';
    revision = 0;
    revokedAfterRead = false;
    members = [
      {
        'account_id': 'teacher-z',
        'role': 'teacher',
        'state': 'active',
        'unit_id': 'f1'
      },
      {
        'account_id': 'audit-account',
        'role': 'auditor',
        'state': 'active',
        'unit_id': null
      },
    ];
    final dio = Dio(BaseOptions(baseUrl: 'https://example.test'));
    dio.interceptors.add(InterceptorsWrapper(onRequest: (options, handler) {
      requests.add(options);
      Object payload;
      if (options.path == '/v1/campus/me/institutions') {
        payload = [
          {
            'institution': {
              'id': 'i1',
              'name': 'Université fictive',
              'state': 'active'
            },
            'membership': {
              'account_id': 'audit-account',
              'role': role,
              'state': 'active',
              'unit_id': null
            },
          }
        ];
      } else if (options.path == '/v1/campus/institutions/i1/members') {
        payload = members;
        if (revokedAfterRead) {
          // Model logout and reauthentication during the directory request.
          revision += 2;
        }
      } else {
        throw StateError('unexpected route: ${options.path}');
      }
      handler.resolve(Response<dynamic>(
          requestOptions: options, data: payload, statusCode: 200));
    }));
    final identity = _Identity();
    final gateway =
        CampusIntelligenceGateway(api: ApiClient(dio: dio), identity: identity);
    query = LoadCampusDirectory(ApiCampusDirectoryReader(
      gateway: gateway,
      workspaceReadPort: ApiCampusWorkspaceReader(
        gateway: gateway,
        identity: identity,
        sessionRevision: () => revision,
      ),
    ));
  });

  test(
      'actual gateway queries only GET, no cache, fresh tenant authority before and after directory',
      () async {
    final result = await query('i1');
    expect(requests.map((r) => r.path), [
      '/v1/campus/me/institutions',
      '/v1/campus/institutions/i1/members',
      '/v1/campus/me/institutions',
    ]);
    expect(requests.every((r) => r.method == 'GET'), isTrue);
    expect(
        requests
            .every((r) => r.headers['Authorization'] == 'Bearer audit-token'),
        isTrue);
    expect(requests.every((r) => r.headers['Cache-Control'] == 'no-store'),
        isTrue);
    expect(
        result.members.map((m) => m.accountId), ['audit-account', 'teacher-z']);
    expect(result.members.last.role, CampusWorkspaceRole.teacher);
    expect(result.members.last.state, CampusDirectoryMemberState.active);
    expect(result.members.last.unitId, 'f1');
  });

  test(
      'student or cross-tenant direct route does not read any membership records',
      () async {
    role = 'student';
    await expectLater(query('i1'), throwsA(isA<CampusWorkspaceException>()));
    expect(requests.map((r) => r.path), ['/v1/campus/me/institutions']);
    requests.clear();
    role = 'auditor';
    await expectLater(query('other'), throwsA(isA<CampusWorkspaceException>()));
    expect(requests.map((r) => r.path), ['/v1/campus/me/institutions']);
  });

  test(
      'same-account session change or duplicate records never return stale directory',
      () async {
    revokedAfterRead = true;
    await expectLater(query('i1'), throwsA(isA<CampusWorkspaceException>()));
    revokedAfterRead = false;
    members.add(members.first);
    await expectLater(query('i1'), throwsA(isA<CampusWorkspaceException>()));
  });
}
