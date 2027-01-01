import 'package:dio/dio.dart';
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
  bool failRename = false;
  CampusRow? faculty;
  int renameCalls = 0;

  @override
  Future<CampusRow> renameUnit(String iid, String uid, CampusRow data) async {
    renameCalls++;
    expect(iid, 'mine');
    expect(uid, 'faculty1');
    expect(data['expected_version'], 1);
    if (failRename) {
      throw DioException(
        requestOptions: RequestOptions(path: '/units'),
        type: DioExceptionType.connectionError,
      );
    }
    faculty = {...faculty!, 'name': data['name'], 'row_version': 2};
    return faculty!;
  }

  @override
  Future<List<CampusRow>> memberships() async {
    seen.add('memberships');
    return [
      {
        'institution': {'id': 'mine', 'state': 'active', 'name': 'Mine'},
        'membership': {'state': 'active', 'role': role},
      },
    ];
  }

  @override
  Future<List<CampusRow>> members(String iid) async {
    seen.add('members:$iid');
    return [];
  }

  @override
  Future<List<CampusRow>> units(String iid) async {
    seen.add('units:$iid');
    return faculty == null ? [] : [faculty!];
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
    ProviderScope(
      overrides: [
        campusSetupGatewayProvider.overrideWithValue(gateway),
        campusSetupAccountAccessProvider.overrideWithValue(
          _AccountAccess(revoked: revoked),
        ),
      ],
      child: MaterialApp(home: CampusSetupPage(institutionId: iid)),
    );

void main() {
  testWidgets(
    'direct setup URL denies a student even in their own institution',
    (tester) async {
      final gateway = _Gateway('student');
      await tester.pumpWidget(_page(gateway, 'mine'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Accès refusé'), findsOneWidget);
      expect(find.text('1. Structure académique'), findsNothing);
      expect(gateway.seen, ['memberships']);
    },
  );

  testWidgets('owner cannot open the configuration of another tenant', (
    tester,
  ) async {
    final gateway = _Gateway('owner');
    await tester.pumpWidget(_page(gateway, 'other'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Accès refusé'), findsOneWidget);
    expect(find.text('1. Structure académique'), findsNothing);
    expect(gateway.seen, ['memberships']);
  });

  testWidgets('revoked session prevents any institutional request', (
    tester,
  ) async {
    final gateway = _Gateway('owner');
    await tester.pumpWidget(_page(gateway, 'mine', revoked: true));
    await tester.pumpAndSettle();
    expect(find.textContaining('Accès refusé'), findsOneWidget);
    expect(gateway.seen, isEmpty);
  });

  testWidgets('active owner can read their own institutional structure', (
    tester,
  ) async {
    final gateway = _Gateway('owner');
    await tester.pumpWidget(_page(gateway, 'mine'));
    await tester.pumpAndSettle();
    expect(find.text('1. Structure académique'), findsOneWidget);
    expect(gateway.seen, [
      'memberships',
      'members:mine',
      'units:mine',
      'periods:mine',
      'cohorts:mine',
      'curricula:mine',
    ]);
  });

  testWidgets('rename updates only after the server confirms a fresh version', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(900, 1000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final gateway = _Gateway('owner')
      ..faculty = {
        'id': 'faculty1',
        'kind': 'faculty',
        'name': 'Sciences',
        'code': 'SCI',
        'active': true,
        'row_version': 1,
      };
    await tester.pumpWidget(_page(gateway, 'mine'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Modifier le nom : Sciences'));
    await tester.pumpAndSettle();
    expect(find.text('Modifier le nom'), findsOneWidget);
    final field = find.descendant(
      of: find.byType(AlertDialog),
      matching: find.byType(TextFormField),
    );
    await tester.enterText(field, 'Sciences exactes');
    await tester.tap(find.text('Enregistrer'));
    await tester.pumpAndSettle();
    expect(gateway.renameCalls, 1);
    expect(find.text('Sciences exactes'), findsOneWidget);
    expect(find.byTooltip('Modifier le nom : Sciences'), findsNothing);
  });

  testWidgets(
    'connection loss keeps unsent form in RAM; no repeat until refreshed',
    (tester) async {
      tester.view.physicalSize = const Size(900, 1000);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final gateway = _Gateway('owner')
        ..failRename = true
        ..faculty = {
          'id': 'faculty1',
          'kind': 'faculty',
          'name': 'Sciences',
          'code': 'SCI',
          'active': true,
          'row_version': 1,
        };
      await tester.pumpWidget(_page(gateway, 'mine'));
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Modifier le nom : Sciences'));
      await tester.pumpAndSettle();
      final field = find.descendant(
        of: find.byType(AlertDialog),
        matching: find.byType(TextFormField),
      );
      await tester.enterText(field, 'Saisie conservée');
      await tester.tap(find.text('Enregistrer'));
      await tester.pumpAndSettle();
      expect(find.text('Saisie conservée'), findsOneWidget);
      expect(
        find.textContaining('Enregistrement non confirmé'),
        findsOneWidget,
      );
      expect(
        tester
            .widget<FilledButton>(
              find.widgetWithText(FilledButton, 'Enregistrer'),
            )
            .onPressed,
        isNull,
      );
      expect(gateway.renameCalls, 1);
      await tester.tap(find.text('Fermer la saisie'));
      await tester.pumpAndSettle();
      expect(find.text('Saisie conservée'), findsNothing);
      gateway.failRename = false;
      await tester.tap(find.byTooltip('Actualiser').first);
      await tester.pumpAndSettle();
      expect(find.text('Sciences'), findsOneWidget);
      expect(gateway.renameCalls, 1);
    },
  );

  testWidgets(
    'same widget changing tenant does not expose prior organization',
    (tester) async {
      final gateway = _Gateway('owner')
        ..faculty = {
          'id': 'faculty1',
          'kind': 'faculty',
          'name': 'Sciences',
          'code': 'SCI',
          'active': true,
          'row_version': 1,
        };
      await tester.pumpWidget(_page(gateway, 'mine'));
      await tester.pumpAndSettle();
      await tester.pumpWidget(_page(gateway, 'other'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Accès refusé'), findsOneWidget);
      expect(find.text('Sciences'), findsNothing);
    },
  );

  testWidgets('changing tenant invalidates an already open old form',
      (tester) async {
    tester.view.physicalSize = const Size(900, 1000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final gateway = _Gateway('owner')
      ..faculty = {
        'id': 'faculty1',
        'kind': 'faculty',
        'name': 'Sciences',
        'code': 'SCI',
        'active': true,
        'row_version': 1,
      };
    await tester.pumpWidget(_page(gateway, 'mine'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Modifier le nom : Sciences'));
    await tester.pumpAndSettle();
    expect(find.text('Modifier le nom'), findsOneWidget);
    await tester.pumpWidget(_page(gateway, 'other'));
    await tester.pumpAndSettle();
    expect(find.byType(AlertDialog), findsNothing);
    expect(find.textContaining('Accès refusé'), findsOneWidget);
    expect(gateway.renameCalls, 0);
  });
}
