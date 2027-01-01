import 'package:edunova/src/core/di/providers.dart';
import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/presentation/campus_workspace_providers.dart';
import 'package:edunova/src/features/campus_invitations/application/invitation_ports.dart';
import 'package:edunova/src/features/campus_invitations/domain/invitation.dart';
import 'package:edunova/src/features/campus_invitations/presentation/invitation_providers.dart';
import 'package:edunova/src/features/campus_invitations/presentation/invitations_page.dart';
import 'package:edunova/src/features/campus_invitations/presentation/join_page.dart';
import 'package:edunova/src/features/identity/application/identity_repository.dart';
import 'package:edunova/src/features/identity/domain/auth_session.dart';
import 'package:edunova/src/features/university_pedagogy/application/teaching_ports.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

PendingInvitation _invitation(String contact, {bool expired = false}) =>
    PendingInvitation(
        id: contact,
        contact: contact,
        role: 'teacher',
        expiresAt: DateTime(2027, 1, 15),
        version: 1,
        expired: expired);

class _Workspace implements CampusWorkspaceReadPort {
  @override
  Future<CampusWorkspace> load(String id) async => CampusWorkspace(
      institutionId: id,
      institutionName: 'Institut fictif',
      accountId: 'a',
      role: CampusWorkspaceRole.owner,
      unitId: null,
      verifiedAt: DateTime(2027),
      permissions: const {'members.invite', 'members.view'});
}

class _Invitations
    implements InvitationReadPort, InvitationCommandPort, WaitingCode {
  final pending = [_invitation('old@example.test', expired: true)];
  final asked = <String>[];
  String? waiting;
  bool forMe = true;
  @override
  Future<InvitationBoard> board(String institution) async => InvitationBoard(
      List.of(pending), const [InvitationUnit('f', 'Santé')]);
  @override
  Future<List<SentInvitation>> invite(String institution, List<String> contacts,
      String role, String? unitId) async {
    asked.add('${contacts.join('+')} $role $unitId');
    return [
      for (final c in contacts) SentInvitation(_invitation(c), 'ABCDEFGHJKLM')
    ];
  }

  @override
  Future<void> cancel(String institution, PendingInvitation invitation) async =>
      pending.removeWhere((p) => p.id == invitation.id);
  @override
  Future<InvitationPreview> preview(String code) async =>
      code.startsWith('ABCD')
          ? InvitationPreview(
              institution: 'Institut fictif',
              role: 'teacher',
              contact: 'r…@example.test',
              forMe: forMe)
          : throw const TeachingFailure('campus_invitation_not_found');
  @override
  Future<String> accept(String code) async => 'i1';
  @override
  Future<String?> read() async => waiting;
  @override
  Future<void> keep(String code) async => waiting = code;
  @override
  Future<void> forget() async => waiting = null;
}

class _Identity implements IdentityRepository {
  _Identity(this.signedIn);
  final bool signedIn;
  @override
  Future<AuthSession?> currentSession() async => signedIn
      ? AuthSession(
          accountId: 'a',
          displayName: 'Rose',
          accessToken: 'fake',
          refreshToken: 'fake',
          expiresAt: DateTime.now().add(const Duration(hours: 1)))
      : null;
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

Future<void> _open(WidgetTester tester, _Invitations work, String path,
    {bool signedIn = true}) async {
  tester.view.physicalSize = const Size(412, 2200);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  Widget named(String text) => Scaffold(body: Text(text));
  final router = GoRouter(initialLocation: path, routes: [
    GoRoute(
        path: '/join',
        builder: (_, s) => JoinPage(code: s.uri.queryParameters['code'])),
    GoRoute(
        path: '/campus/invitations/:id',
        builder: (_, s) => InvitationsPage(id: s.pathParameters['id']!)),
    GoRoute(
        path: '/campus/workspace/:id',
        builder: (_, s) => named('WORKSPACE ${s.pathParameters['id']}')),
    GoRoute(path: '/register', builder: (_, __) => named('REGISTER')),
  ]);
  addTearDown(router.dispose);
  await tester.pumpWidget(ProviderScope(overrides: [
    campusWorkspaceQueryProvider
        .overrideWithValue(LoadCampusWorkspace(_Workspace())),
    identityRepositoryProvider.overrideWithValue(_Identity(signedIn)),
    invitationReadProvider.overrideWithValue(work),
    invitationCommandProvider.overrideWithValue(work),
    waitingCodeProvider.overrideWithValue(work),
  ], child: MaterialApp.router(routerConfig: router)));
  await tester.pumpAndSettle();
}

void main() {
  test('a pasted list is read whatever the separator', () {
    final typed = TypedContacts.read(
        'rose@example.test, +243 970 123 456\n0970-123-456;rose\n\nrose@example.test');
    expect(typed.valid,
        ['rose@example.test', '+243 970 123 456', '0970-123-456']);
    expect(typed.wrong, ['rose']);
  });

  test('the message carries everything, to the right number', () {
    final sent =
        SentInvitation(_invitation('+243970123456'), 'ABCDEFGHJKLM');
    final text = invitationMessage(sent, 'Institut', 'Enseignant', '');
    expect(text, contains('ABCD-EFGH-JKLM'));
    expect(text, contains('+243970123456'));
    expect(text, contains('15/01/2027'));
    final channels = invitationChannels('+243970123456', text);
    expect(channels.map((c) => c.label), ['WhatsApp', 'SMS']);
    expect(channels.first.uri.toString(),
        startsWith('https://wa.me/243970123456?text=Bonjour%2C%20Institut'));
    expect(channels.first.uri.queryParameters['text'], text);
  });

  testWidgets('several people are invited at once, then their codes are shared',
      (tester) async {
    final work = _Invitations();
    await _open(tester, work, '/campus/invitations/i1');
    expect(find.text('En attente (1)'), findsOneWidget);
    expect(find.textContaining('plus valable'), findsOneWidget);
    await tester.enterText(
        find.byType(TextField).first, 'rose@example.test\npas une adresse');
    await tester.tap(find.text('Fonction'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Enseignant').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Créer les invitations'));
    await tester.pumpAndSettle();
    expect(work.asked, isEmpty);
    expect(find.textContaining('À corriger : pas une adresse'), findsOneWidget);
    await tester.enterText(
        find.byType(TextField).first, 'rose@example.test\n0970123456');
    await tester.tap(find.text('Créer les invitations'));
    await tester.pumpAndSettle();
    expect(work.asked, ['rose@example.test+0970123456 teacher null']);
    expect(find.text('À envoyer maintenant'), findsOneWidget);
    expect(find.text('ABCD-EFGH-JKLM'), findsNWidgets(2));
    expect(find.text('WhatsApp'), findsNWidgets(2));
  });

  testWidgets('a link opened before signing in is kept', (tester) async {
    final work = _Invitations();
    await _open(tester, work, '/join?code=ABCDEFGHJKLM', signedIn: false);
    expect(find.text('Vous êtes invité'), findsOneWidget);
    expect(find.text('Institut fictif'), findsNothing);
    expect(work.waiting, 'ABCDEFGHJKLM');
    await tester.tap(find.text('Créer mon compte'));
    await tester.pumpAndSettle();
    expect(find.text('REGISTER'), findsOneWidget);
  });

  testWidgets('the right person joins and lands in the workspace',
      (tester) async {
    final work = _Invitations()..waiting = 'ABCDEFGHJKLM';
    await _open(tester, work, '/join');
    expect(find.text('Institut fictif'), findsOneWidget);
    await tester.tap(find.text('Rejoindre'));
    await tester.pumpAndSettle();
    expect(find.text('WORKSPACE i1'), findsOneWidget);
    expect(work.waiting, isNull);
  });

  testWidgets('another account is told so, a wrong code is explained',
      (tester) async {
    final work = _Invitations()..forMe = false;
    await _open(tester, work, '/join?code=ABCDEFGHJKLM');
    expect(find.textContaining('pour r…@example.test'), findsOneWidget);
    expect(find.text('Rejoindre'), findsNothing);
    expect(find.text('Changer de compte'), findsOneWidget);
  });

  testWidgets('an unknown code can be typed again', (tester) async {
    await _open(tester, _Invitations(), '/join?code=ZZZZZZZZZZZZ');
    expect(find.textContaining('Ce code n’existe pas'), findsOneWidget);
    expect(find.text('Continuer'), findsOneWidget);
  });
}
