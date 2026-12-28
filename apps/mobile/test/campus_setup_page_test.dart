import 'package:edunova/src/core/network/api_client.dart';
import 'package:edunova/src/core/security/local_account_access.dart';
import 'package:edunova/src/features/campus/infrastructure/campus_setup_gateway.dart';
import 'package:edunova/src/features/campus/presentation/campus_setup_page.dart';
import 'package:edunova/src/features/identity/application/identity_repository.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class _UnusedIdentity implements IdentityRepository {
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

/// The real secure-storage session queue is tested separately. Use a fake
/// account guard and gateway here so no platform channels, Dio transformer,
/// or timer-backed operations leak into the widget test's fake async zone.
class _AccountAccess extends LocalAccountAccess {
  _AccountAccess({this.revoked = false});
  final bool revoked;
  @override
  int captureRevision() => 1;
  @override
  Future<void> assertUnchanged(int revision, {bool owned = false}) async {
    if (revoked || revision != 1 || !owned) throw StateError('session changed');
  }
}

class _Gateway extends CampusSetupGateway {
  _Gateway(this.role) : super(api: ApiClient(), identity: _UnusedIdentity());
  final String role;
  final seen = <String>[];

  @override
  Future<List<CampusRow>> memberships() async {
    seen.add('memberships');
    return [
      {'institution': {'id': 'mine', 'state': 'active', 'name': 'Mine'},
        'membership': {'state': 'active', 'role': role}},
    ];
  }

  @override
  Future<List<CampusRow>> units(String iid) async {
    seen.add('units:$iid');
    return [];
  }

  @override
  Future<List<CampusRow>> periods(String iid) async {
    seen.add('periods:$iid');
    return [];
  }

  @override
  Future<List<CampusRow>> cohorts(String iid) async {
    seen.add('cohorts:$iid');
    return [];
  }

  @override
  Future<List<CampusRow>> curricula(String iid) async {
    seen.add('curricula:$iid');
    return [];
  }
}

Widget _page(_Gateway gateway, String iid, {bool revoked = false}) =>
    ProviderScope(overrides: [
      campusSetupGatewayProvider.overrideWithValue(gateway),
      campusSetupAccountAccessProvider.overrideWithValue(_AccountAccess(revoked: revoked)),
    ], child: MaterialApp(home: CampusSetupPage(institutionId: iid)));

void main() {
  testWidgets('direct setup URL denies a student even in their own institution', (tester) async {
    final gateway = _Gateway('student');
    await tester.pumpWidget(_page(gateway, 'mine'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Accès refusé'), findsOneWidget);
    expect(find.text('1. Structure académique'), findsNothing);
    expect(gateway.seen, ['memberships']);
  });

  testWidgets('owner cannot open the configuration of another tenant', (tester) async {
    final gateway = _Gateway('owner');
    await tester.pumpWidget(_page(gateway, 'other'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Accès refusé'), findsOneWidget);
    expect(find.text('1. Structure académique'), findsNothing);
    expect(gateway.seen, ['memberships']);
  });

  testWidgets('revoked session prevents any institutional request', (tester) async {
    final gateway = _Gateway('owner');
    await tester.pumpWidget(_page(gateway, 'mine', revoked: true));
    await tester.pumpAndSettle();
    expect(find.textContaining('Accès refusé'), findsOneWidget);
    expect(gateway.seen, isEmpty);
  });

  testWidgets('active owner can read their own institutional structure', (tester) async {
    final gateway = _Gateway('owner');
    await tester.pumpWidget(_page(gateway, 'mine'));
    await tester.pumpAndSettle();
    expect(find.text('1. Structure académique'), findsOneWidget);
    expect(gateway.seen, ['memberships', 'units:mine', 'periods:mine', 'cohorts:mine', 'curricula:mine']);
  });
}
