import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/presentation/campus_workspace_providers.dart';
import 'package:edunova/src/features/university_pedagogy/application/assessment_ports.dart';
import 'package:edunova/src/features/university_pedagogy/domain/assessment_models.dart';
import 'package:edunova/src/features/university_pedagogy/presentation/assessment_page.dart';
import 'package:edunova/src/features/university_pedagogy/presentation/attendance_page.dart';
import 'package:edunova/src/features/university_pedagogy/presentation/secure_board.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class _Workspace implements CampusWorkspaceReadPort {
  CampusWorkspaceRole role = CampusWorkspaceRole.teacher;
  bool online = true;
  @override
  Future<CampusWorkspace> load(String i) async {
    if (!online) {
      throw const CampusWorkspaceException(CampusWorkspaceFailure.unavailable);
    }
    return CampusWorkspace(
        institutionId: i,
        institutionName: 'Institut test',
        accountId: 'a',
        role: role,
        unitId: null,
        verifiedAt: DateTime(2026));
  }
}

class _Gateway
    implements
        AttendanceReadPort,
        AttendanceCommandPort,
        AssessmentReadPort,
        AssessmentCommandPort {
  String attendanceState = 'draft';
  String bookState = 'open';
  int changes = 0, readCalls = 0;
  bool studentResult = false;
  @override
  Future<AttendanceBoard> attendance(String i, String lesson) async {
    readCalls++;
    return AttendanceBoard(
        AttendanceSessionView(
            's', attendanceState, changes + 1, DateTime(2026), DateTime(2027)),
        const [
          AttendanceRow(RosterStudent('student', 'Alice Test', 'M001'), null)
        ],
        null,
        []);
  }

  @override
  Future<void> transitionAttendance(
      String i, AttendanceSessionView s, bool open) async {
    attendanceState = open ? 'open' : 'closed';
    changes++;
  }

  @override
  Future<GradebookBoard> gradebook(String i, String o,
      {required bool student}) async {
    readCalls++;
    if (student) {
      return GradebookBoard(null, [], [], [], [],
          result: studentResult
              ? const ResultView(85, true, true, ['Examen : 17/20'])
              : null);
    }
    return GradebookBoard(
        GradebookView('g', 'Carnet', bookState, 50, changes + 1),
        const [RosterStudent('student', 'Alice Test', 'M001')],
        const [GradeComponentView('c', 'Examen', 'exam', 100, 20, null)],
        [],
        []);
  }

  @override
  Future<void> transitionBook(String i, GradebookView g, String action,
      {String? reason}) async {
    bookState = action == 'lock' ? 'locked' : 'published';
    changes++;
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

Widget _app(_Workspace w, _Gateway g, Widget page) => ProviderScope(overrides: [
      campusWorkspaceQueryProvider.overrideWithValue(LoadCampusWorkspace(w)),
      attendanceReadProvider.overrideWithValue(g),
      attendanceCommandProvider.overrideWithValue(g),
      assessmentReadProvider.overrideWithValue(g),
      assessmentCommandProvider.overrideWithValue(g),
    ], child: MaterialApp(home: page));
void main() {
  testWidgets(
      'teacher opens then closes attendance, with reloaded named roster',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final w = _Workspace(), g = _Gateway();
    await tester.pumpWidget(
        _app(w, g, const AttendancePage(institutionId: 'i', lessonId: 'l')));
    await tester.pumpAndSettle();
    expect(find.text('Alice Test'), findsOneWidget);
    await tester.tap(find.text('Ouvrir l’appel'));
    await tester.pumpAndSettle();
    expect(g.changes, 1);
    expect(find.text('Afficher le QR dynamique'), findsOneWidget);
    await tester.tap(find.text('Clôturer l’appel'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Confirmer'));
    await tester.pumpAndSettle();
    expect(g.changes, 2);
    expect(g.attendanceState, 'closed');
    expect(find.text('Afficher le QR dynamique'), findsNothing);
  });
  testWidgets('student never sees staff roster or unpublished grades',
      (tester) async {
    final w = _Workspace()..role = CampusWorkspaceRole.student;
    final g = _Gateway();
    await tester.pumpWidget(
        _app(w, g, const AssessmentPage(institutionId: 'i', offeringId: 'o')));
    await tester.pumpAndSettle();
    expect(find.textContaining('Aucun résultat publié'), findsOneWidget);
    expect(find.text('Alice Test'), findsNothing);
    expect(find.text('Verrouiller le carnet'), findsNothing);
    g.studentResult = true;
    await tester.tap(find.byTooltip('Actualiser'));
    await tester.pumpAndSettle();
    expect(find.text('85.00 %'), findsOneWidget);
    expect(find.text('Examen : 17/20'), findsOneWidget);
  });
  testWidgets('role revoked before lock request means no write',
      (tester) async {
    final w = _Workspace(), g = _Gateway();
    await tester.pumpWidget(
        _app(w, g, const AssessmentPage(institutionId: 'i', offeringId: 'o')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Verrouiller le carnet'));
    await tester.pumpAndSettle();
    w.role = CampusWorkspaceRole.auditor;
    await tester.tap(find.text('Confirmer'));
    await tester.pumpAndSettle();
    expect(g.changes, 0);
    expect(find.text('Alice Test'), findsNothing);
    expect(find.text('Réessayer'), findsOneWidget);
  });
}
