import 'dart:async';

import 'package:dio/dio.dart';
import 'package:edunova/src/core/network/api_client.dart';
import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/infrastructure/api_campus_workspace_reader.dart';
import 'package:edunova/src/features/campus_intelligence/infrastructure/campus_intelligence_gateway.dart';
import 'package:edunova/src/features/identity/application/identity_repository.dart';
import 'package:edunova/src/features/identity/domain/auth_session.dart';
import 'package:flutter_test/flutter_test.dart';

AuthSession _session(String account) => AuthSession(
  accountId: account,
  displayName: 'Compte fictif',
  accessToken: 'fake',
  refreshToken: 'fake',
  expiresAt: DateTime.now().add(const Duration(hours: 1)),
);

class _Identity implements IdentityRepository {
  AuthSession? session = _session('account-1');
  @override
  Future<AuthSession?> currentSession() async => session;
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

Map<String, dynamic> _row({
  String id = 'i1',
  String account = 'account-1',
  String role = 'owner',
  String institutionState = 'active',
  String membershipState = 'active',
  String? unit,
}) => {
  'institution': {
    'id': id,
    'name': 'Institut fictif',
    'state': institutionState,
  },
  'membership': {
    'account_id': account,
    'role': role,
    'state': membershipState,
    'unit_id': unit,
  },
};

class _Gateway extends CampusIntelligenceGateway {
  _Gateway(_Identity identity) : super(api: ApiClient(), identity: identity);
  List<Map<String, dynamic>> rows = [_row()];
  Object? error;
  Completer<List<Map<String, dynamic>>>? delayed;
  @override
  Future<List<Map<String, dynamic>>> institutions() async {
    if (error != null) throw error!;
    final wait = delayed;
    if (wait != null) return await wait.future;
    return rows;
  }
}

Matcher _failure(CampusWorkspaceFailure failure) => throwsA(
  isA<CampusWorkspaceException>().having((e) => e.failure, 'failure', failure),
);

void main() {
  late _Identity identity;
  late _Gateway gateway;
  late LoadCampusWorkspace load;
  var revision = 0;
  setUp(() {
    revision = 0;
    identity = _Identity();
    gateway = _Gateway(identity);
    load = LoadCampusWorkspace(
      ApiCampusWorkspaceReader(
        gateway: gateway,
        identity: identity,
        clock: () => DateTime(2026, 12, 28, 8, 30),
        sessionRevision: () => revision,
      ),
    );
  });
  test(
    'fresh server membership is bound to account and requested institution',
    () async {
      gateway.rows.add(_row(id: 'other', role: 'teacher'));
      final result = await load('i1');
      expect(result.accountId, 'account-1');
      expect(result.role, CampusWorkspaceRole.owner);
      expect(result.institutionName, 'Institut fictif');
      expect(result.verifiedAt, DateTime(2026, 12, 28, 8, 30));
    },
  );
  test(
    'unknown, inactive, duplicate, cross-account membership fails closed',
    () async {
      for (final invalid in [
        <Map<String, dynamic>>[_row(id: 'other')],
        [_row(account: 'other')],
        [_row(role: 'platform_admin')],
        [_row(role: 'faculty_admin')],
        [_row(role: 'faculty_admin', unit: '../other')],
        [_row(institutionState: 'suspended')],
        [_row(membershipState: 'invited')],
        [_row(membershipState: 'revoked')],
        [_row(), _row(role: 'student')],
      ]) {
        gateway.rows = invalid;
        await expectLater(
          load('i1'),
          _failure(CampusWorkspaceFailure.forbidden),
        );
      }
    },
  );
  test(
    'account transition during delayed response discards old tenant data',
    () async {
      gateway.delayed = Completer();
      final pending = load('i1');
      await Future<void>.delayed(Duration.zero);
      identity.session = _session('account-2');
      gateway.delayed!.complete(gateway.rows);
      await expectLater(
        pending,
        _failure(CampusWorkspaceFailure.authentication),
      );
    },
  );
  test(
    'same account logout and login during request invalidates the projection',
    () async {
      gateway.delayed = Completer();
      final pending = load('i1');
      await Future<void>.delayed(Duration.zero);
      identity.session = _session('account-1');
      revision += 2;
      gateway.delayed!.complete(gateway.rows);
      await expectLater(
        pending,
        _failure(CampusWorkspaceFailure.authentication),
      );
    },
  );
  test('network failure never returns last positive authority', () async {
    await load('i1');
    gateway.error = DioException(
      requestOptions: RequestOptions(),
      type: DioExceptionType.connectionError,
    );
    await expectLater(load('i1'), _failure(CampusWorkspaceFailure.unavailable));
    gateway.error = null;
    gateway.rows = [_row(membershipState: 'suspended')];
    await expectLater(load('i1'), _failure(CampusWorkspaceFailure.forbidden));
  });
}
