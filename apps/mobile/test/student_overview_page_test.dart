import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/presentation/campus_workspace_providers.dart';
import 'package:edunova/src/features/student_overview/application/student_overview_ports.dart';
import 'package:edunova/src/features/student_overview/domain/student_overview.dart';
import 'package:edunova/src/features/student_overview/infrastructure/api_student_overview.dart';
import 'package:edunova/src/features/student_overview/presentation/student_overview_page.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class _Workspace implements CampusWorkspaceReadPort {
  _Workspace(this.role);
  final CampusWorkspaceRole role;
  @override
  Future<CampusWorkspace> load(String id) async => CampusWorkspace(
      institutionId: id,
      institutionName: 'Institut fictif',
      accountId: 'a',
      role: role,
      unitId: null,
      verifiedAt: DateTime(2027));
}

/// What the server sends to the registrar: a status, never the amounts.
Map<String, dynamic> _file({bool amounts = false}) => {
      'student': {
        'id': 's',
        'name': 'Aline Fictive',
        'matricule': 'M-001',
        'state': 'active',
        'cohort': 'Bac 1'
      },
      'attention': [
        {'code': 'registration_missing', 'blocking': true, 'due_on': null, 'blocks': ['courses', 'exams']},
        {'code': 'payment_due', 'blocking': false, 'due_on': '2027-01-15'}
      ],
      'registrations': [
        {'state': 'enrolled', 'year': '2026-2027', 'cohort': 'Bac 1'}
      ],
      'contacts': {'phone': '+243000000000', 'email': null},
      'academics': {
        'progress': {'earned': 30, 'total': 60},
        'courses': [
          {
            'title': 'Histologie',
            'semester': 1,
            'state': 'validated',
            'credits': 5,
            'percent': 72.5
          }
        ]
      },
      'attendance_percent': 91,
      'finance': {
        'up_to_date': true,
        if (amounts)
          'balances': [
            {
              'currency': 'USD',
              'charged_minor': 45000,
              'paid_minor': 30000,
              'remaining_minor': 15000,
              'overdue_minor': 0
            }
          ]
      },
      'requests': <dynamic>[],
      'documents': <dynamic>[],
      'history': <dynamic>[],
    };

class _Reads implements StudentOverviewReadPort {
  _Reads({this.amounts = false});
  final bool amounts;
  final asked = <String>[];
  int files = 0;
  @override
  Future<StudentSearchResult> search(String institution, String text) async {
    asked.add(text);
    return StudentSearchResult([studentOverviewFrom(_file()).student]);
  }

  @override
  Future<StudentOverview> overview(String institution, String student) async {
    files++;
    return studentOverviewFrom(_file(amounts: amounts));
  }

  @override
  Future<StudentOverview> mine(String institution) =>
      overview(institution, 's');
}

Future<void> _open(WidgetTester tester, CampusWorkspaceRole role, _Reads reads,
    Widget page) async {
  tester.view.physicalSize = const Size(412, 2400);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(ProviderScope(overrides: [
    campusWorkspaceQueryProvider
        .overrideWithValue(LoadCampusWorkspace(_Workspace(role))),
    studentOverviewReadProvider.overrideWithValue(reads),
  ], child: MaterialApp(home: page)));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('the registrar sees what blocks, and no amount', (tester) async {
    await _open(tester, CampusWorkspaceRole.registrar, _Reads(),
        const StudentOverviewPage(id: 'i', studentId: 's'));
    expect(find.text('Aline Fictive'), findsOneWidget);
    expect(find.text('Pas d’inscription pour l’année en cours'), findsOneWidget);
    expect(find.text('Bloque : les cours, les examens.'), findsOneWidget);
    expect(find.text('Solde à payer avant le 15/01/2027'), findsOneWidget);
    expect(find.text('30 sur 60'), findsOneWidget);
    expect(find.text('91 %'), findsOneWidget);
    await tester.tap(find.widgetWithText(ChoiceChip, 'Frais'));
    await tester.pumpAndSettle();
    expect(find.textContaining('réservés aux finances'), findsOneWidget);
    expect(find.textContaining('USD'), findsNothing);
    await tester.tap(find.widgetWithText(ChoiceChip, 'Cours et cotes'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Semestre 1'));
    await tester.pumpAndSettle();
    expect(find.text('14,5 / 20'), findsOneWidget);
  });

  testWidgets('a student reads the amounts of their own file', (tester) async {
    await _open(tester, CampusWorkspaceRole.student, _Reads(amounts: true),
        const StudentOverviewPage(id: 'i'));
    await tester.tap(find.widgetWithText(ChoiceChip, 'Frais'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Reste à payer : 150,00'), findsOneWidget);
  });

  testWidgets('a teacher is refused before anything is read', (tester) async {
    final reads = _Reads();
    await _open(tester, CampusWorkspaceRole.teacher, reads,
        const StudentOverviewPage(id: 'i', studentId: 's'));
    expect(find.textContaining('Accès refusé'), findsOneWidget);
    expect(reads.files, 0);
  });

  testWidgets('nothing is listed before a real search', (tester) async {
    final reads = _Reads();
    await _open(tester, CampusWorkspaceRole.registrar, reads,
        const StudentSearchPage(id: 'i'));
    expect(reads.asked, isEmpty);
    await tester.enterText(find.byType(TextField), 'a');
    await tester.tap(find.byTooltip('Lancer la recherche'));
    await tester.pumpAndSettle();
    expect(reads.asked, isEmpty);
    await tester.enterText(find.byType(TextField), 'aline');
    await tester.tap(find.byTooltip('Lancer la recherche'));
    await tester.pumpAndSettle();
    expect(reads.asked, ['aline']);
    expect(find.text('Aline Fictive'), findsOneWidget);
  });
}
