import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/presentation/campus_workspace_providers.dart';
import 'package:edunova/src/features/resits/application/resit_ports.dart';
import 'package:edunova/src/features/resits/domain/resit_models.dart';
import 'package:edunova/src/features/resits/presentation/resit_pages.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class _Workspace implements CampusWorkspaceReadPort {
  const _Workspace(this.role);
  final CampusWorkspaceRole role;
  @override
  Future<CampusWorkspace> load(String id) async => CampusWorkspace(
      institutionId: id,
      institutionName: 'Institut fictif',
      accountId: 'a',
      role: role,
      unitId: null,
      verifiedAt: DateTime(2026));
}

class _Resits implements ResitQueries, ResitCommands {
  double? given;
  bool published = false;
  int version = 1;

  @override
  Future<ResitSheet> sheet(String i, String course) async => ResitSheet(
          session: const ResitSessionView(
              name: 'Rattrapage', cohort: '', kept: 'best', passMark: 10),
          course: ResitCourseView(
              id: 'c',
              title: 'Algèbre',
              version: version,
              published: published),
          mayEnter: true,
          mayPlan: true,
          mayPublish: true,
          lines: [
            ResitLine(
                id: 'l',
                version: version,
                name: 'Alice Test',
                matricule: 'M1',
                first: 7.5,
                obtained: given,
                retained: given,
                passed: given == null ? null : given! >= 10)
          ]);
  @override
  Future<void> mark(
      String i, String course, ResitLine line, double? obtained) async {
    given = obtained;
    version++;
  }

  @override
  Future<void> publish(String i, ResitCourseView course) async =>
      published = true;

  @override
  Future<ResitHome> home(String i, {required bool student}) async =>
      const ResitHome(owed: [
        OwedCourses('Deuxième session', true, [OwedCourse('Chimie', 4, 8.25)])
      ], mine: [
        MyResit(
            title: 'Algèbre',
            session: 'Rattrapage',
            first: 7.5,
            published: true,
            obtained: 12,
            retained: 12,
            passed: true)
      ]);
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

Future<void> _open(WidgetTester tester, CampusWorkspaceRole role,
    _Resits resits, Widget page) async {
  tester.view.physicalSize = const Size(412, 1400);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(ProviderScope(overrides: [
    campusWorkspaceQueryProvider
        .overrideWithValue(LoadCampusWorkspace(_Workspace(role))),
    resitQueriesProvider.overrideWithValue(resits),
    resitCommandsProvider.overrideWithValue(resits),
  ], child: MaterialApp(home: page)));
  await tester.pumpAndSettle();
}

void main() {
  test('marks are written the French way', () {
    expect([7.5, 12.0, 8.25].map(twentieth), ['7,5/20', '12/20', '8,25/20']);
  });

  testWidgets('a teacher enters the mark, then publishes the complete sheet',
      (tester) async {
    final resits = _Resits();
    await _open(tester, CampusWorkspaceRole.teacher, resits,
        const ResitSheetPage(institutionId: 'i', courseId: 'c'));
    expect(find.text('Il manque encore une cote avant de publier.'),
        findsOneWidget);
    expect(find.text('Publier les cotes'), findsNothing);
    await tester.tap(find.text('Alice Test'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Présent : écrire la cote'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), '12,5');
    await tester.tap(find.text('Valider'));
    await tester.pumpAndSettle();
    expect(resits.given, 12.5);
    await tester.tap(find.text('Publier les cotes'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Confirmer'));
    await tester.pumpAndSettle();
    expect(
        find.text('Cotes publiées : elles ne changent plus.'), findsOneWidget);
    expect(find.text('Publier les cotes'), findsNothing);
  });

  testWidgets('a student sees what is owed and what was passed',
      (tester) async {
    await _open(tester, CampusWorkspaceRole.student, _Resits(),
        const ResitsPage(institutionId: 'i'));
    expect(find.text('Mes crédits en dette'), findsOneWidget);
    expect(find.text('8,25/20'), findsOneWidget);
    expect(find.text('Rattrapage • première cote : 7,5/20 • rattrapage : 12/20'),
        findsOneWidget);
  });
}
