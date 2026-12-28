import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/presentation/campus_workspace_providers.dart';
import 'package:edunova/src/features/university_pedagogy/application/teaching_ports.dart';
import 'package:edunova/src/features/university_pedagogy/domain/teaching_models.dart';
import 'package:edunova/src/features/university_pedagogy/presentation/teaching_page.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class _Workspace implements CampusWorkspaceReadPort {
  CampusWorkspaceRole role = CampusWorkspaceRole.owner;
  bool online = true;
  @override
  Future<CampusWorkspace> load(String institutionId) async {
    if (!online) {
      throw const CampusWorkspaceException(CampusWorkspaceFailure.unavailable);
    }
    return CampusWorkspace(
        institutionId: institutionId,
        institutionName: 'Institut test',
        accountId: 'a',
        role: role,
        unitId: null,
        verifiedAt: DateTime(2026));
  }
}

class _Gateway implements TeachingReadPort, TeachingCommandPort {
  int plans = 0;
  List<TeachingLesson> lessons = [];
  final offering =
      const TeachingOffering('o', 'Physique générale', 'published', 3);
  bool fetched = false;
  @override
  Future<List<TeachingOffering>> offerings(String i) async => [offering];
  @override
  Future<TeachingCatalog> catalog(String i) async =>
      const TeachingCatalog([], [], []);
  @override
  Future<TeachingBoard> board(String i, String o,
      {required bool administrator}) async {
    fetched = true;
    return TeachingBoard(offering, lessons, const [], const {'teacher'},
        administrator ? 'ue' : null, const [], const []);
  }

  @override
  Future<void> plan(
      String i, String o, String title, DateTime starts, DateTime ends) async {
    plans++;
    lessons.add(TeachingLesson('s', title, starts, ends, 'planned', '', 1));
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

Widget _app(_Workspace workspace, _Gateway gateway) => ProviderScope(
        overrides: [
          campusWorkspaceQueryProvider
              .overrideWithValue(LoadCampusWorkspace(workspace)),
          teachingReadProvider.overrideWithValue(gateway),
          teachingCommandProvider.overrideWithValue(gateway),
        ],
        child: const MaterialApp(
            home: TeachingPage(institutionId: 'i', offeringId: 'o')));

void main() {
  testWidgets(
      'teacher creates real command and sees refreshed lesson at mobile width',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final workspace = _Workspace()..role = CampusWorkspaceRole.teacher;
    final gateway = _Gateway();
    await tester.pumpWidget(_app(workspace, gateway));
    await tester.pumpAndSettle();
    expect(find.text('Physique générale'), findsOneWidget);
    await tester.tap(find.text('Planifier une séance'));
    await tester.pumpAndSettle();
    final fields = find.byType(TextField);
    await tester.enterText(fields.at(0), 'Mouvement rectiligne');
    await tester.enterText(fields.at(1), '2026-12-29 08:00');
    await tester.enterText(fields.at(2), '2026-12-29 10:00');
    await tester.tap(find.text('Valider'));
    await tester.pumpAndSettle();
    expect(gateway.plans, 1);
    expect(find.text('Mouvement rectiligne'), findsOneWidget);
    expect(find.text('Enregistré par le serveur.'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('student sees no write action; auditor cannot even load board',
      (tester) async {
    final workspace = _Workspace()..role = CampusWorkspaceRole.student;
    final gateway = _Gateway();
    await tester.pumpWidget(_app(workspace, gateway));
    await tester.pumpAndSettle();
    expect(gateway.fetched, isTrue);
    expect(find.text('Planifier une séance'), findsNothing);
    expect(find.text('Créer un plan'), findsNothing);
    workspace.role = CampusWorkspaceRole.auditor;
    gateway.fetched = false;
    await tester.tap(find.byTooltip('Actualiser'));
    await tester.pumpAndSettle();
    expect(gateway.fetched, isFalse);
    expect(find.text('Physique générale'), findsNothing);
  });

  testWidgets(
      'offline and role change block a pending write and clear stale data',
      (tester) async {
    final workspace = _Workspace()..role = CampusWorkspaceRole.teacher;
    final gateway = _Gateway();
    await tester.pumpWidget(_app(workspace, gateway));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Planifier une séance'));
    await tester.pumpAndSettle();
    final fields = find.byType(TextField);
    await tester.enterText(fields.at(0), 'Séance');
    await tester.enterText(fields.at(1), '2026-12-29 08:00');
    await tester.enterText(fields.at(2), '2026-12-29 10:00');
    workspace.online = false;
    await tester.tap(find.text('Valider'));
    await tester.pumpAndSettle();
    expect(gateway.plans, 0);
    expect(find.text('Physique générale'), findsNothing);
    expect(find.text('Réessayer'), findsOneWidget);
  });
}
