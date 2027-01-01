import 'dart:typed_data';

import 'package:edunova/src/core/di/providers.dart';
import 'package:edunova/src/features/admissions/application/admission_ports.dart';
import 'package:edunova/src/features/admissions/application/staff_admission_ports.dart';
import 'package:edunova/src/features/admissions/domain/staff_admission_models.dart';
import 'package:edunova/src/features/admissions/presentation/admission_providers.dart';
import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/presentation/campus_workspace_providers.dart';
import 'package:edunova/src/features/identity/application/identity_repository.dart';
import 'package:edunova/src/features/identity/domain/auth_session.dart';
import 'package:edunova/src/features/student_lists/application/student_list_ports.dart';
import 'package:edunova/src/features/student_lists/domain/student_list.dart';
import 'package:edunova/src/features/student_lists/presentation/claim_page.dart';
import 'package:edunova/src/features/student_lists/presentation/student_list_page.dart';
import 'package:edunova/src/features/student_lists/presentation/student_list_providers.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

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

class _Cohorts implements StaffAdmissionQueries {
  @override
  Future<List<CohortChoice>> cohorts(String institution) async =>
      const [CohortChoice('c1', 'p', 'y', 'BAC1 Médecine · 2026-2027')];
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _Commands implements StaffAdmissionCommands {
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _Lists implements StudentListQueries, StudentListCommands {
  _Lists(this.lines);
  final List<ListLine> lines;
  final asked = <String>[];
  String? refusal;

  @override
  Future<CheckedList> check(
      String institution, ListFile file, String? cohort) async {
    if (refusal != null) throw AdmissionFailure(refusal!);
    asked.add('check ${file.name} $cohort');
    return CheckedList(agreed: 'vu', lines: lines, unused: const ['Sexe']);
  }

  @override
  Future<EnrolledList> enrol(String institution, ListFile file, String? cohort,
      String agreed, bool leaveOutWrong) async {
    asked.add('enrol $agreed $leaveOutWrong');
    return const EnrolledList(1, ['c1']);
  }

  @override
  Future<Uint8List> template(String institution) => throw UnimplementedError();
  @override
  Future<Uint8List> accessSlips(String institution, String cohort) =>
      throw UnimplementedError();
  @override
  Future<String> accessCode(String institution, String student) async => '';
}

class _Claims implements AccountClaims {
  String? given;
  @override
  Future<AccountToClaim> preview(String code) async => code == 'ABCDEFGHJKLM'
      ? const AccountToClaim('Institut fictif', 'Jean Kabeya')
      : throw const ClaimFailure('account_claim_not_found');
  @override
  Future<void> accept(String code, String login, String password) async =>
      given = '$code $login';
}

class _Identity implements IdentityRepository {
  String? signedIn;
  @override
  Future<AuthSession> login(
      {required String login,
      required String password,
      String? deviceName}) async {
    signedIn = login;
    return AuthSession(
        accountId: 'a',
        displayName: 'Jean',
        accessToken: 'fake',
        refreshToken: 'fake',
        expiresAt: DateTime.now().add(const Duration(hours: 1)));
  }

  @override
  Future<AuthSession?> currentSession() async => null;
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

const _new = ListLine(
    number: 4, name: 'KABEYA Jean', state: 'new', promotion: 'BAC1 Médecine');
const _wrong = ListLine(
    number: 5,
    name: 'MWAMBA',
    state: 'to_correct',
    problems: ['name_incomplete', 'phone_invalid']);

Future<void> _tall(WidgetTester tester) async {
  tester.view.physicalSize = const Size(412, 2400);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
}

Future<void> _open(WidgetTester tester, _Lists lists) async {
  await _tall(tester);
  await tester.pumpWidget(ProviderScope(overrides: [
    campusWorkspaceQueryProvider
        .overrideWithValue(LoadCampusWorkspace(_Workspace())),
    staffAdmissionQueriesProvider.overrideWithValue(_Cohorts()),
    staffAdmissionCommandsProvider.overrideWithValue(_Commands()),
    studentListQueriesProvider.overrideWithValue(lists),
    studentListCommandsProvider.overrideWithValue(lists),
    pickListProvider
        .overrideWithValue(() async => const ListFile('liste.xlsx', [80, 75])),
  ], child: const MaterialApp(home: StudentListPage(id: 'i1'))));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Choisir le fichier'));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Vérifier la liste'));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('a correct list is checked, agreed, then enrolled',
      (tester) async {
    final lists = _Lists(const [_new]);
    await _open(tester, lists);
    expect(lists.asked, ['check liste.xlsx null']);
    expect(find.text('Rien n’est encore enregistré.'), findsOneWidget);
    expect(find.text('Colonnes non reprises : Sexe.'), findsOneWidget);
    await tester.tap(find.text('Inscrire 1 étudiant'));
    await tester.pumpAndSettle();
    expect(lists.asked, hasLength(1));
    await tester.tap(find.text('Confirmer'));
    await tester.pumpAndSettle();
    expect(lists.asked.last, 'enrol vu false');
    expect(find.text('1 étudiant de plus'), findsOneWidget);
    expect(find.text('Préparer les codes'), findsOneWidget);
  });

  testWidgets('each wrong line says why, and can be left out', (tester) async {
    final lists = _Lists(const [_new, _wrong]);
    await _open(tester, lists);
    expect(
        find.text(
            'Ligne 5 · le nom ou le prénom manque · le téléphone n’est pas correct'),
        findsOneWidget);
    await tester.tap(find.text('Inscrire sans les erreurs (1)'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Confirmer'));
    await tester.pumpAndSettle();
    expect(lists.asked.last, 'enrol vu true');
  });

  testWidgets('a file that cannot be read says what to do', (tester) async {
    final lists = _Lists(const [])..refusal = 'student_list_names_missing';
    await _open(tester, lists);
    expect(find.textContaining('Aucune colonne « Nom »'), findsOneWidget);
    expect(find.text('Vérifier la liste'), findsOneWidget);
  });

  testWidgets('a student activates the account with the code', (tester) async {
    await _tall(tester);
    final claims = _Claims(), identity = _Identity();
    final router = GoRouter(initialLocation: '/claim', routes: [
      GoRoute(path: '/claim', builder: (_, __) => const ClaimPage()),
      GoRoute(
          path: '/bootstrap',
          builder: (_, __) => const Scaffold(body: Text('DEDANS'))),
    ]);
    addTearDown(router.dispose);
    await tester.pumpWidget(ProviderScope(overrides: [
      accountClaimsProvider.overrideWithValue(claims),
      identityRepositoryProvider.overrideWithValue(identity),
    ], child: MaterialApp.router(routerConfig: router)));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'ZZZZZZZZZZZZ');
    await tester.tap(find.text('Continuer'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Ce code n’existe pas'), findsOneWidget);
    await tester.enterText(find.byType(TextField), 'ABCDEFGHJKLM');
    await tester.tap(find.text('Continuer'));
    await tester.pumpAndSettle();
    expect(find.text('Jean Kabeya'), findsOneWidget);
    await tester.enterText(find.byType(TextField).first, 'jean@example.test');
    await tester.enterText(find.byType(TextField).last, 'mot-de-passe');
    await tester.tap(find.widgetWithText(FilledButton, 'Activer mon compte'));
    await tester.pumpAndSettle();
    expect(claims.given, 'ABCDEFGHJKLM jean@example.test');
    expect(identity.signedIn, 'jean@example.test');
    expect(find.text('DEDANS'), findsOneWidget);
  });
}
