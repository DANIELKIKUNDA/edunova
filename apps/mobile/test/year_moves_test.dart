import 'package:edunova/src/features/admissions/application/staff_admission_ports.dart';
import 'package:edunova/src/features/admissions/presentation/admission_providers.dart';
import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/presentation/campus_workspace_providers.dart';
import 'package:edunova/src/features/year_moves/application/year_move_ports.dart';
import 'package:edunova/src/features/year_moves/domain/year_move.dart';
import 'package:edunova/src/features/year_moves/presentation/year_moves_page.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class _Workspace implements CampusWorkspaceReadPort {
  @override
  Future<CampusWorkspace> load(String id) async => CampusWorkspace(
      institutionId: id,
      institutionName: 'Institut fictif',
      accountId: 'a',
      role: CampusWorkspaceRole.owner,
      unitId: null,
      verifiedAt: DateTime.now());
}

class _Staff implements StaffAdmissionQueries, StaffAdmissionCommands {
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

YearCohort _cohort(String id, String level, int year,
        {String programme = 'p', bool ready = true}) =>
    YearCohort(
        id: id,
        name: 'Promotion $id',
        level: level,
        programme: programme,
        year: '$year',
        starts: DateTime(year, 9),
        hasCourses: ready);

final _all = [
  _cohort('now', 'BAC1', 2026),
  _cohort('up', 'BAC2', 2027),
  _cohort('again', 'Bac 1', 2027),
  _cohort('other', 'BAC2', 2027, programme: 'q'),
  _cohort('empty', 'BAC2', 2027, ready: false),
  _cohort('past', 'BAC2', 2025),
];

class _Moves implements YearMoveQueries, YearMoveCommands {
  final asked = <String>[];
  @override
  Future<List<YearCohort>> cohorts(String institution) async => _all;
  @override
  Future<CheckedMoves> check(
      String i, String origin, String? upper, String? same) async {
    asked.add('check $origin $upper $same');
    return const CheckedMoves('vu', [
      YearMoveLine(
          name: 'KABEYA Jean',
          matricule: 'M1',
          move: 'advance',
          destination: 'Promotion up'),
      YearMoveLine(
          name: 'MBAYO Luc', matricule: 'M2', problem: 'decision_missing'),
    ]);
  }

  @override
  Future<int> apply(String i, String origin, String? upper, String? same,
      String agreed) async {
    asked.add('apply $agreed');
    return 1;
  }
}

void main() {
  test('only later promotions of the same programme are proposed', () {
    List<String> ids(bool repeat) =>
        _all.first.destinations(_all, repeat: repeat).map((c) => c.id).toList();
    expect(ids(false), ['up']);
    expect(ids(true), ['again']);
  });

  testWidgets('the office sees who moves before anything is written',
      (tester) async {
    tester.view.physicalSize = const Size(412, 2200);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final moves = _Moves();
    await tester.pumpWidget(ProviderScope(overrides: [
      campusWorkspaceQueryProvider
          .overrideWithValue(LoadCampusWorkspace(_Workspace())),
      staffAdmissionQueriesProvider.overrideWithValue(_Staff()),
      staffAdmissionCommandsProvider.overrideWithValue(_Staff()),
      yearMoveQueriesProvider.overrideWithValue(moves),
      yearMoveCommandsProvider.overrideWithValue(moves),
    ], child: const MaterialApp(home: YearMovesPage(id: 'i'))));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(DropdownButtonFormField<String?>).first);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Promotion now · 2026').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Voir le résultat'));
    await tester.pumpAndSettle();
    expect(moves.asked, ['check now up again']);
    expect(find.text('M2 · le jury n’a pas encore tout décidé'), findsOneWidget);
    await tester.tap(find.text('Réinscrire 1 étudiant'));
    await tester.pumpAndSettle();
    expect(moves.asked, hasLength(1));
    await tester.tap(find.text('Confirmer'));
    await tester.pumpAndSettle();
    expect(moves.asked.last, 'apply vu');
    expect(find.text('1 étudiant réinscrit'), findsOneWidget);
  });
}
