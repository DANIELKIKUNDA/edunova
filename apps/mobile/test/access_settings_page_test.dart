import 'package:edunova/src/features/access_control/application/access_ports.dart';
import 'package:edunova/src/features/access_control/domain/access_settings.dart';
import 'package:edunova/src/features/access_control/presentation/access_settings_page.dart';
import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/presentation/campus_workspace_providers.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class _Workspace implements CampusWorkspaceReadPort {
  _Workspace(this.permissions);
  final Set<String> permissions;
  @override
  Future<CampusWorkspace> load(String id) async => CampusWorkspace(
      institutionId: id,
      institutionName: 'Institut fictif',
      accountId: 'a',
      role: CampusWorkspaceRole.rector,
      unitId: null,
      verifiedAt: DateTime(2027),
      permissions: permissions);
}

class _Access implements AccessReadPort, AccessCommandPort {
  final saved = <String>[];
  @override
  Future<AccessSettings> settings(String institution) async =>
      const AccessSettings(permissions: [
        AccessPermission('student.finance', 'Dossier étudiant',
            'Voir les montants des frais',
            group: 'Consultation', sensitive: true, needs: {'student.open'}),
        AccessPermission('student.open', 'Dossier étudiant', 'Ouvrir un dossier',
            group: 'Consultation'),
        AccessPermission('finance.collect', 'Finances', 'Encaisser',
            group: 'Caisse', writes: true),
      ], watched: [
        WatchedPair({'student.finance', 'finance.collect'}, 'À séparer.')
      ], profiles: [
        AccessProfile(
            key: 'owner',
            title: 'Responsable',
            permissions: {},
            version: 0,
            fixed: true),
        AccessProfile(
            key: 'registrar', title: 'Apparitorat', permissions: {}, version: 0),
        AccessProfile(
            key: 'p_1',
            title: 'Chef de section soir',
            permissions: {},
            version: 1,
            custom: true),
      ], models: [
        (code: 'institute', label: 'Institut supérieur')
      ], members: [
        AccessMember('m', 'Paul Fictif', 'registrar')
      ], assignments: [], units: [
        (code: 'u', label: 'Section du soir')
      ]);
  @override
  Future<HoldRules> holdRules(String institution) async => const HoldRules(0, [
        HoldReason('payment_overdue', 'Un paiement est en retard', {}),
        HoldReason('library_overdue', 'Un livre n’a pas été rendu', {'library'}),
      ], [
        (code: 'transcript', label: 'La délivrance d’un relevé de cotes'),
        (code: 'library', label: 'Un nouvel emprunt à la bibliothèque')
      ]);
  @override
  Future<void> saveProfile(String institution, AccessProfile? current,
          String title, Set<String> permissions) async =>
      saved.add('${current?.key} $title ${(permissions.toList()..sort()).join(',')}');
  @override
  Future<void> assign(String institution, String account, String profile,
          String? unit) async =>
      saved.add('$account $profile $unit');
  @override
  Future<void> saveHoldRules(String institution, HoldRules current,
          Map<String, Set<String>> blocked) async =>
      saved.add('blocked $blocked');
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

Future<_Access> _open(WidgetTester tester, Set<String> permissions) async {
  tester.view.physicalSize = const Size(412, 1600);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  final access = _Access();
  await tester.pumpWidget(ProviderScope(overrides: [
    campusWorkspaceQueryProvider
        .overrideWithValue(LoadCampusWorkspace(_Workspace(permissions))),
    accessReadProvider.overrideWithValue(access),
    accessCommandProvider.overrideWithValue(access),
  ], child: const MaterialApp(home: AccessSettingsPage(id: 'i'))));
  await tester.pumpAndSettle();
  return access;
}

void main() {
  testWidgets('a function is renamed and a box is ticked', (tester) async {
    final access = await _open(tester, {'settings.access_view', 'settings.access', 'settings.assign'});
    expect(find.text('Règles'), findsNothing);
    await tester.tap(find.text('Apparitorat'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).first, 'Appariteur central');
    await tester.tap(find.text('Dossier étudiant'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Voir les montants des frais'));
    await tester.pumpAndSettle();
    expect(find.text('2 sur 2'), findsOneWidget);
    await tester.tap(find.text('Enregistrer'));
    await tester.pumpAndSettle();
    expect(access.saved,
        ['registrar Appariteur central student.finance,student.open']);
  });

  testWidgets('a function is copied, searched and watched', (tester) async {
    final access = await _open(
        tester, {'settings.access_view', 'settings.access', 'settings.assign'});
    await tester.tap(find.byTooltip('Dupliquer Apparitorat'));
    await tester.pumpAndSettle();
    expect(find.text('Apparitorat (copie)'), findsOneWidget);
    await tester.enterText(find.byType(TextField).last, 'encaisser');
    await tester.pumpAndSettle();
    expect(find.text('Dossier étudiant'), findsNothing);
    await tester.tap(find.text('Encaisser'));
    await tester.enterText(find.byType(TextField).last, 'montants');
    await tester.pumpAndSettle();
    await tester.tap(find.text('Voir les montants des frais'));
    await tester.pumpAndSettle();
    expect(find.text('À séparer.'), findsOneWidget);
    await tester.tap(find.text('Enregistrer'));
    await tester.pumpAndSettle();
    expect(access.saved.single, startsWith('null Apparitorat (copie) '));
  });

  testWidgets('whoever may only look changes nothing', (tester) async {
    await _open(tester, {'settings.access_view'});
    expect(find.text('Créer une fonction'), findsNothing);
    await tester.tap(find.text('Apparitorat'));
    await tester.pumpAndSettle();
    expect(find.text('Enregistrer'), findsNothing);
  });

  testWidgets('a function is given for one section', (tester) async {
    final access = await _open(tester, {'settings.access_view', 'settings.access', 'settings.assign'});
    await tester.tap(find.text('Personnes'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Ajouter une fonction à Paul Fictif'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Chef de section soir'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Section du soir'));
    await tester.pumpAndSettle();
    expect(access.saved, ['m p_1 u']);
  });

  testWidgets('a debt blocks what the institution switches on', (tester) async {
    final access = await _open(tester, {'settings.holds'});
    expect(find.text('Fonctions'), findsNothing);
    await tester.tap(find.byType(Switch).first);
    await tester.pumpAndSettle();
    expect(access.saved, [
      'blocked {payment_overdue: {transcript}, library_overdue: {library}}'
    ]);
  });

  testWidgets('without the permission nothing is read', (tester) async {
    await _open(tester, {'student.open'});
    expect(find.textContaining('Accès refusé'), findsOneWidget);
  });
}
