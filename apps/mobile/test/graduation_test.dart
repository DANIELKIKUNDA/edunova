import 'dart:typed_data';

import 'package:edunova/src/features/admissions/application/staff_admission_ports.dart';
import 'package:edunova/src/features/admissions/presentation/admission_providers.dart';
import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/presentation/campus_workspace_providers.dart';
import 'package:edunova/src/features/graduation/application/graduation_ports.dart';
import 'package:edunova/src/features/graduation/domain/graduation.dart';
import 'package:edunova/src/features/graduation/presentation/graduation_page.dart';
import 'package:edunova/src/features/graduation/presentation/my_degrees.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class _Workspace implements CampusWorkspaceReadPort {
  const _Workspace(this.permissions);
  final Set<String> permissions;
  @override
  Future<CampusWorkspace> load(String id) async => CampusWorkspace(
      institutionId: id,
      institutionName: 'Institut fictif',
      accountId: 'a',
      role: CampusWorkspaceRole.academicAdmin,
      unitId: null,
      permissions: permissions,
      verifiedAt: DateTime.now());
}

class _Staff implements StaffAdmissionQueries, StaffAdmissionCommands {
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

const _short = GraduateLine(
    id: 's2',
    name: 'MBAYO Luc',
    matricule: 'M2',
    credits: 60,
    problem: 'credits_missing');

class _Graduation implements GraduationQueries, GraduationCommands {
  final asked = <String>[];
  var register = <Degree>[];
  @override
  Future<GraduationBoard> board(String institution) async => GraduationBoard(
          const [
            EndingCohort(
                id: 'c', name: 'Bac 3', year: '2026-2027', programme: 'Biologie')
          ],
          const {
            DegreeGrade.bachelor: 180,
            DegreeGrade.master: 120,
            DegreeGrade.doctorate: 180,
            DegreeGrade.other: 60
          },
          register);
  @override
  Future<CheckedGraduates> check(String i, DegreeTerms t) async {
    asked.add('check ${t.title} ${t.credits.toInt()} ${t.wholeProgramme}');
    return const CheckedGraduates('vu', [
      GraduateLine(
          id: 's1',
          name: 'KABEYA Jean',
          matricule: 'M1',
          credits: 180,
          average: 14.5,
          honour: 'Bien'),
      _short,
    ]);
  }

  @override
  Future<int> confer(String i, DegreeTerms terms, String agreed) async {
    asked.add('confer $agreed');
    register = const [
      Degree(
          id: 'd',
          number: '2027/0001',
          name: 'KABEYA Jean',
          matricule: 'M1',
          title: 'Licence en Biologie',
          on: '2027-07-15')
    ];
    return 1;
  }

  @override
  Future<void> recognise(String i, String cohort, List<String> students,
          double credits, String reason) async =>
      asked.add('recognise $students ${credits.toInt()} $reason');
  @override
  Future<(int, int)> prepareDiplomas(String i, List<String> degrees) async {
    asked.add('prepare $degrees');
    return (1, 0);
  }

  @override
  Future<void> withdraw(String i, String degree, String reason) async {}
  @override
  Future<List<Degree>> mine(String i) async => register;
  @override
  Future<Uint8List> diploma(String i, String document) async => Uint8List(0);
  @override
  Future<Uint8List> diplomas(String i, List<String> degrees) async =>
      Uint8List(0);
}

const _all = {
  'graduation.view',
  'graduation.confer',
  'graduation.credits',
  'documents.issue',
  'documents.view'
};

Future<_Graduation> _open(WidgetTester tester, Set<String> permissions) async {
  tester.view.physicalSize = const Size(412, 2800);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  final graduation = _Graduation();
  await tester.pumpWidget(ProviderScope(overrides: [
    campusWorkspaceQueryProvider
        .overrideWithValue(LoadCampusWorkspace(_Workspace(permissions))),
    staffAdmissionQueriesProvider.overrideWithValue(_Staff()),
    staffAdmissionCommandsProvider.overrideWithValue(_Staff()),
    graduationQueriesProvider.overrideWithValue(graduation),
    graduationCommandsProvider.overrideWithValue(graduation),
  ], child: const MaterialApp(home: GraduationPage(id: 'i'))));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Promotion').first);
  await tester.pumpAndSettle();
  await tester.tap(find.text('Bac 3 · 2026-2027').last);
  await tester.pumpAndSettle();
  await tester.tap(find.text('Contrôler tout le cycle'));
  await tester.pumpAndSettle();
  return graduation;
}

void main() {
  test('each refusal says what is left to do', () {
    expect(graduateProblem(_short), '60 crédits acquis, pas assez');
    expect(
        graduateProblem(const GraduateLine(
            id: 's',
            name: 'n',
            matricule: 'm',
            credits: 1,
            missing: ['Chimie', 'Physique'],
            problem: 'courses_missing')),
        'reste à réussir : Chimie, Physique');
  });

  testWidgets('the degree is checked, conferred, then its diploma prepared',
      (tester) async {
    final graduation = await _open(tester, _all);
    expect(graduation.asked, ['check Licence en Biologie 180 false']);
    expect(find.text('M1 · 180 crédits · 14,50/20 · Bien'), findsOneWidget);
    await tester.tap(find.text('Conférer à 1 étudiant'));
    await tester.pumpAndSettle();
    expect(graduation.asked, hasLength(1));
    await tester.tap(find.text('Confirmer'));
    await tester.pumpAndSettle();
    expect(graduation.asked.last, 'confer vu');
    expect(find.text('2027/0001 · KABEYA Jean'), findsOneWidget);
    await tester.tap(find.text('Préparer 1 diplôme'));
    await tester.pumpAndSettle();
    expect(graduation.asked.last, 'prepare [d]');
    expect(find.text('1 diplôme prêt.'), findsOneWidget);
  });

  testWidgets('credits from elsewhere are recognised, then checked again',
      (tester) async {
    final graduation = await _open(tester, _all);
    await tester.tap(find.text('Reconnaître des crédits'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Tous'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Continuer'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextFormField).at(0), '120');
    await tester.tap(find.text('Reconnaître'));
    await tester.pumpAndSettle();
    expect(find.text('Champ obligatoire'), findsOneWidget);
    await tester.enterText(find.byType(TextFormField).at(1), 'Relevés vus');
    await tester.tap(find.text('Reconnaître'));
    await tester.pumpAndSettle();
    expect(graduation.asked.skip(1), [
      'recognise [s2] 120 Relevés vus',
      'check Licence en Biologie 180 false'
    ]);
  });

  testWidgets('whoever may only look finds no button to confer',
      (tester) async {
    await _open(tester, {'graduation.view'});
    expect(find.text('Cycle terminé (1)'), findsOneWidget);
    expect(find.textContaining('Conférer à'), findsNothing);
    expect(find.text('Reconnaître des crédits'), findsNothing);
  });
}
