import 'package:edunova/src/features/admissions/application/staff_admission_ports.dart';
import 'package:edunova/src/features/admissions/presentation/admission_providers.dart';
import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/presentation/campus_workspace_providers.dart';
import 'package:edunova/src/features/next_cycle/application/next_cycle_ports.dart';
import 'package:edunova/src/features/next_cycle/domain/next_cycle.dart';
import 'package:edunova/src/features/next_cycle/presentation/next_cycle_page.dart';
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

class _Cycle implements NextCycleQueries, NextCycleCommands {
  final asked = <String>[];
  @override
  Future<NextCycleBoard> board(String institution) async =>
      const NextCycleBoard([
        Entrance(
            id: 'm1', name: 'Master 1', year: '2027-2028', programme: 'Nutrition')
      ], [
        Graduate(
            id: 's1',
            name: 'KABEYA Jean',
            matricule: 'M1',
            title: 'Licence en Nutrition',
            on: '2027-07-15',
            honour: 'Distinction'),
        Graduate(
            id: 's2',
            name: 'MBAYO Luc',
            matricule: 'M2',
            title: 'Licence en Nutrition',
            on: '2027-07-15'),
      ]);
  @override
  Future<EnteredCycle> enter(
      String i, String entrance, List<String> students) async {
    asked.add('$entrance $students');
    return const EnteredCycle(1, ['MBAYO Luc']);
  }
}

void main() {
  testWidgets('graduates are chosen, confirmed, then registered',
      (tester) async {
    tester.view.physicalSize = const Size(412, 2200);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final cycle = _Cycle();
    await tester.pumpWidget(ProviderScope(overrides: [
      campusWorkspaceQueryProvider
          .overrideWithValue(LoadCampusWorkspace(_Workspace())),
      staffAdmissionQueriesProvider.overrideWithValue(_Staff()),
      staffAdmissionCommandsProvider.overrideWithValue(_Staff()),
      nextCycleQueriesProvider.overrideWithValue(cycle),
      nextCycleCommandsProvider.overrideWithValue(cycle),
    ], child: const MaterialApp(home: NextCyclePage(id: 'i'))));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(DropdownButtonFormField<String>));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Master 1 · 2027-2028').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'kabeya');
    await tester.pumpAndSettle();
    expect(find.text('MBAYO Luc'), findsNothing);
    await tester.tap(find.text('KABEYA Jean'));
    await tester.enterText(find.byType(TextField), '');
    await tester.pumpAndSettle();
    await tester.tap(find.text('MBAYO Luc'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Inscrire 2 étudiants'));
    await tester.pumpAndSettle();
    expect(cycle.asked, isEmpty);
    await tester.tap(find.text('Confirmer'));
    await tester.pumpAndSettle();
    expect(cycle.asked, ['m1 [s1, s2]']);
    expect(
        find.text(
            '1 étudiant inscrit. En attente, à cause d’un blocage sur le dossier : MBAYO Luc.'),
        findsOneWidget);
  });
}
