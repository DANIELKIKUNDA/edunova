import 'package:edunova/src/features/access_control/application/access_ports.dart';
import 'package:edunova/src/features/access_control/domain/student_holds.dart';
import 'package:edunova/src/features/access_control/presentation/access_settings_page.dart';
import 'package:edunova/src/features/access_control/presentation/student_holds_page.dart';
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
      role: CampusWorkspaceRole.registrar,
      unitId: null,
      verifiedAt: DateTime(2027),
      permissions: permissions);
}

class _Holds implements StudentHoldsReadPort, StudentHoldsCommandPort {
  final saved = <String>[];
  @override
  Future<StudentHolds> studentHolds(String institution, String student) async =>
      const StudentHolds(situations: [
        StudentSituation('Diplôme d’État manquant', ['diploma'], [])
      ], placed: [
        StudentHold('h', 'Diplôme d’État manquant', ['diploma'], active: true)
      ], waivers: [], processes: [
        (code: 'diploma', label: 'La délivrance d’un diplôme')
      ]);
  @override
  Future<void> placeHold(String institution, String student, String reason,
          Set<String> processes, DateTime? expiresOn) async =>
      saved.add('place $reason ${processes.join()} $expiresOn');
  @override
  Future<void> releaseHold(String institution, String student, String hold,
          String note) async =>
      saved.add('release $hold $note');
  @override
  Future<void> grantWaiver(String institution, String student, String reason,
          Set<String> processes, DateTime until) async =>
      saved.add('waive');
}

Future<_Holds> _open(WidgetTester tester, Set<String> permissions) async {
  tester.view.physicalSize = const Size(412, 1600);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  final holds = _Holds();
  await tester.pumpWidget(ProviderScope(overrides: [
    campusWorkspaceQueryProvider
        .overrideWithValue(LoadCampusWorkspace(_Workspace(permissions))),
    studentHoldsReadProvider.overrideWithValue(holds),
    studentHoldsCommandProvider.overrideWithValue(holds),
  ], child: const MaterialApp(home: StudentHoldsPage(id: 'i', studentId: 's'))));
  await tester.pumpAndSettle();
  return holds;
}

void main() {
  testWidgets('a hold needs a reason and a process', (tester) async {
    final holds = await _open(tester, {'holds.view', 'holds.place'});
    expect(find.text('Lever'), findsNothing);
    expect(find.text('Accorder une dérogation'), findsNothing);
    await tester.tap(find.text('Bloquer une démarche'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'Matériel non rendu');
    await tester.tap(find.text('Valider'));
    await tester.pumpAndSettle();
    expect(find.text('Choisissez au moins une démarche.'), findsOneWidget);
    await tester.tap(find.byType(CheckboxListTile));
    await tester.tap(find.text('Valider'));
    await tester.pumpAndSettle();
    expect(holds.saved, ['place Matériel non rendu diploma null']);
  });

  testWidgets('a hold is lifted with a reason', (tester) async {
    final holds = await _open(tester, {'holds.view', 'holds.release'});
    await tester.tap(find.text('Lever'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'Pièce reçue');
    await tester.tap(find.text('Valider'));
    await tester.pumpAndSettle();
    expect(holds.saved, ['release h Pièce reçue']);
  });

  testWidgets('without the permission nothing is read', (tester) async {
    await _open(tester, {'student.open'});
    expect(find.textContaining('Accès refusé'), findsOneWidget);
  });
}
