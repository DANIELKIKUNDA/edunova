import 'dart:typed_data';

import 'package:edunova/src/features/admissions/application/admission_ports.dart';
import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/presentation/campus_workspace_providers.dart';
import 'package:edunova/src/features/university_pedagogy/application/assessment_ports.dart';
import 'package:edunova/src/features/university_pedagogy/application/marks_list_ports.dart';
import 'package:edunova/src/features/university_pedagogy/domain/assessment_models.dart';
import 'package:edunova/src/features/university_pedagogy/domain/marks_list.dart';
import 'package:edunova/src/features/university_pedagogy/presentation/marks_list_page.dart';
import 'package:edunova/src/features/university_pedagogy/presentation/secure_board.dart';
import 'package:edunova/src/shared/files/pick_list.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class _Workspace implements CampusWorkspaceReadPort {
  @override
  Future<CampusWorkspace> load(String id) async => CampusWorkspace(
      institutionId: id,
      institutionName: 'Institut fictif',
      accountId: 'a',
      role: CampusWorkspaceRole.teacher,
      unitId: null,
      verifiedAt: DateTime(2026));
}

class _Books implements AssessmentReadPort {
  _Books(this.state);
  final String state;
  @override
  Future<GradebookBoard> gradebook(String i, String o,
          {required bool student}) async =>
      GradebookBoard(
          GradebookView('g', 'Carnet', state, 50, 1),
          const [RosterStudent('s', 'Alice Test', 'M001')],
          const [GradeComponentView('c', 'Examen', 'exam', 100, 20, null)],
          const [],
          const []);
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _Lists implements MarksListQueries, MarksListCommands {
  _Lists(this.entries, {this.refusal});
  final List<MarkEntry> entries;
  final String? refusal;
  final asked = <String>[];
  @override
  Future<CheckedMarks> check(
      String i, String book, ListFile file, String? component) async {
    if (refusal != null) throw AdmissionFailure(refusal!);
    return CheckedMarks(
        agreed: 'vu',
        entries: entries,
        components: const ['Examen'],
        withoutMark: const ['Bruno Test']);
  }

  @override
  Future<int> record(String i, String book, ListFile file, String? component,
      String agreed, bool leaveOutWrong) async {
    asked.add('$book $agreed $leaveOutWrong');
    return 1;
  }

  @override
  Future<Uint8List> sheet(String i, String book) => throw UnimplementedError();
}

Future<void> _open(WidgetTester tester, _Lists lists,
    {String state = 'open'}) async {
  tester.view.physicalSize = const Size(412, 2400);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(ProviderScope(
      overrides: [
        campusWorkspaceQueryProvider
            .overrideWithValue(LoadCampusWorkspace(_Workspace())),
        assessmentReadProvider.overrideWithValue(_Books(state)),
        marksListQueriesProvider.overrideWithValue(lists),
        marksListCommandsProvider.overrideWithValue(lists),
        pickListProvider.overrideWithValue(
            () async => const ListFile('cotes.xlsx', [80, 75])),
      ],
      child: const MaterialApp(
          home: MarksListPage(institutionId: 'i', offeringId: 'o'))));
  await tester.pumpAndSettle();
  if (state != 'open') return;
  await tester.tap(find.text('Choisir le fichier'));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Vérifier la liste'));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('a changed mark shows both values before anything is written',
      (tester) async {
    final lists = _Lists(const [
      MarkEntry(
          number: 2,
          name: 'Alice Test',
          state: 'changed',
          component: 'Examen',
          mark: '9',
          before: '12',
          lowered: true)
    ]);
    await _open(tester, lists);
    expect(find.text('12 → 9'), findsOneWidget);
    expect(find.text('Encore sans cote après cet import : Bruno Test.'),
        findsOneWidget);
    await tester.tap(find.text('Enregistrer 1 cote'));
    await tester.pumpAndSettle();
    expect(lists.asked, isEmpty);
    expect(find.textContaining('dont 1 à la baisse'), findsOneWidget);
    await tester.tap(find.text('Confirmer'));
    await tester.pumpAndSettle();
    expect(lists.asked, ['g vu false']);
    expect(find.text('1 cote enregistrée'), findsOneWidget);
  });

  testWidgets('a wrong mark says why', (tester) async {
    await _open(
        tester,
        _Lists(const [
          MarkEntry(
              number: 3,
              name: 'Alice Test',
              state: 'to_correct',
              component: 'Examen',
              mark: '25',
              problem: 'mark_out_of_scale')
        ]));
    expect(
        find.text('Ligne 3 · Examen · cote hors du maximum'), findsOneWidget);
    expect(find.textContaining('Enregistrer'), findsNothing);
  });

  testWidgets('a refused file says what to do', (tester) async {
    await _open(tester, _Lists(const [], refusal: 'marks_list_scale_differs'));
    expect(find.textContaining('un autre maximum'), findsOneWidget);
  });

  testWidgets('a locked gradebook takes no list', (tester) async {
    await _open(tester, _Lists(const []), state: 'locked');
    expect(find.textContaining('verrouillé'), findsOneWidget);
    expect(find.text('Choisir le fichier'), findsNothing);
  });
}
