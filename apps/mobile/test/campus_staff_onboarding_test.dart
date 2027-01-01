import 'package:edunova/src/core/di/providers.dart';
import 'package:edunova/src/features/academic_profile/application/academic_profile_repository.dart';
import 'package:edunova/src/features/academic_profile/domain/academic_profile.dart';
import 'package:edunova/src/features/campus/presentation/campus_page.dart';
import 'package:edunova/src/features/identity/application/session_store.dart';
import 'package:edunova/src/features/identity/application/identity_repository.dart';
import 'package:edunova/src/features/identity/presentation/security_page.dart';
import 'package:edunova/src/features/profile/presentation/profile_page.dart';
import 'package:edunova/src/features/identity/domain/auth_session.dart';
import 'package:edunova/src/features/onboarding/presentation/bootstrap_page.dart';
import 'package:edunova/src/features/onboarding/presentation/onboarding_page.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';

class _Store implements SessionStore {
  AuthSession? session = AuthSession(
    accountId: 'staff-1',
    displayName: 'Responsable fictif',
    accessToken: 'fake',
    refreshToken: 'fake',
    expiresAt: DateTime.now().add(const Duration(hours: 1)),
  );
  @override
  Future<AuthSession?> read() async => session;
  @override
  Future<void> save(AuthSession session) async => this.session = session;
  @override
  Future<void> clear() async => session = null;
}

class _Identity implements IdentityRepository {
  _Identity(this.store);
  final _Store store;

  @override
  Future<AuthSession?> currentSession() => store.read();

  @override
  Future<List<DeviceSession>> listSessions() async => [
        DeviceSession(
          id: 'session-1',
          createdAt: DateTime.now(),
          expiresAt: DateTime.now().add(const Duration(hours: 1)),
          active: true,
          deviceName: 'Téléphone fictif',
        ),
      ];

  @override
  Future<void> logoutAll() => store.clear();

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _ProfileRepository implements AcademicProfileRepository {
  AcademicProfile? saved;
  int writes = 0;
  @override
  Future<AcademicProfile?> getActive() async => saved;
  @override
  Stream<AcademicProfile?> watchActive() => Stream.value(saved);
  @override
  Future<void> save(AcademicProfile profile) async {
    writes++;
    saved = profile;
  }
}

GoRouter _router({String initial = '/bootstrap'}) => GoRouter(
      initialLocation: initial,
      routes: [
        GoRoute(path: '/bootstrap', builder: (_, __) => const BootstrapPage()),
        GoRoute(
            path: '/onboarding', builder: (_, __) => const OnboardingPage()),
        GoRoute(path: '/campus', builder: (_, __) => const CampusPage()),
        GoRoute(
            path: '/campus/workspace/:id',
            builder: (_, state) =>
                Scaffold(body: Text('WORKSPACE ${state.pathParameters['id']}'))),
        GoRoute(
            path: '/home',
            builder: (_, __) => const Scaffold(body: Text('PERSONAL HOME'))),
        GoRoute(
            path: '/login',
            builder: (_, __) => const Scaffold(body: Text('SIGN-IN'))),
        GoRoute(path: '/profile', builder: (_, __) => const ProfilePage()),
        GoRoute(path: '/security', builder: (_, __) => const SecurityPage()),
      ],
    );

Widget _app(
  GoRouter router,
  _Store store,
  _ProfileRepository profile, {
  List<Map<String, dynamic>> memberships = const [],
}) =>
    ProviderScope(
      overrides: [
        sessionStoreProvider.overrideWithValue(store),
        identityRepositoryProvider.overrideWithValue(_Identity(store)),
        authSessionProvider.overrideWith((ref) => store.read()),
        entitlementProvider.overrideWith((ref) => Stream.value(null)),
        academicProfileRepositoryProvider.overrideWithValue(profile),
        campusMembershipsProvider.overrideWith((ref) async => memberships),
        campusVerifiedAlumniProvider.overrideWith((ref) async => []),
      ],
      child: MaterialApp.router(routerConfig: router),
    );

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  testWidgets(
      'invited staff bypasses personal profile, keeps invitation pending, and reopens Campus on restart',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(400, 820));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final store = _Store();
    final repo = _ProfileRepository();
    final router = _router();
    addTearDown(router.dispose);
    await tester.pumpWidget(_app(router, store, repo, memberships: [
      {
        'institution': {
          'id': 'i1',
          'name': 'Institut invité',
          'state': 'active'
        },
        'membership': {
          'account_id': 'staff-1',
          'role': 'rector',
          'state': 'invited',
          'unit_id': null
        },
      },
    ]));
    await tester.pumpAndSettle();
    final choice = find.text('Accéder à mon université');
    expect(choice.hitTestable(), findsOneWidget);
    expect(find.text('Configure ton parcours'), findsOneWidget);
    await tester.tap(choice);
    await tester.pumpAndSettle();
    expect(find.text('Mon université'), findsOneWidget);
    expect(find.text('Recteur · Invitation en attente'), findsOneWidget);
    expect(find.text('Ouvrir mon espace'), findsNothing);
    expect(repo.writes, 0);
    expect(repo.saved, isNull);

    // Simulate a fresh bootstrap rather than a back gesture.
    router.go('/bootstrap');
    await tester.pumpAndSettle();
    expect(find.text('Mon université'), findsOneWidget);
    expect(find.text('Configure ton parcours'), findsNothing);
    expect(repo.writes, 0);
    await tester.tap(find.byTooltip('Mon compte'));
    await tester.pumpAndSettle();
    expect(find.text('Moi'), findsOneWidget);
    expect(find.text('Mon identifiant EduNova'), findsOneWidget);
    final security = find.text('Sécurité et appareils');
    await tester.ensureVisible(security);
    await tester.pumpAndSettle();
    await tester.tap(security);
    await tester.pumpAndSettle();
    final signOut = find.text('Déconnecter tous les appareils');
    await tester.ensureVisible(signOut);
    await tester.pumpAndSettle();
    await tester.tap(signOut);
    await tester.pumpAndSettle();
    expect(find.text('SIGN-IN'), findsOneWidget);
    expect(store.session, isNull);
    expect(repo.writes, 0);
  });

  testWidgets('someone who already works somewhere lands on the day of work',
      (tester) async {
    final router = _router();
    addTearDown(router.dispose);
    await tester
        .pumpWidget(_app(router, _Store(), _ProfileRepository(), memberships: [
      {
        'institution': {'id': 'i1', 'name': 'Institut', 'state': 'active'},
        'membership': {
          'account_id': 'staff-1',
          'role': 'cashier',
          'state': 'active',
          'unit_id': null
        },
      },
    ]));
    await tester.pumpAndSettle();
    expect(find.text('WORKSPACE i1'), findsOneWidget);
    expect(find.text('Configure ton parcours'), findsNothing);
  });

  testWidgets(
      'new institution owner can enter Campus without a fabricated profile and return to personal choice',
      (tester) async {
    final store = _Store();
    final repo = _ProfileRepository();
    final router = _router();
    addTearDown(router.dispose);
    await tester.pumpWidget(_app(router, store, repo));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Accéder à mon université'));
    await tester.pumpAndSettle();
    expect(find.text('Créer un établissement'), findsOneWidget);
    expect(repo.writes, 0);
    final personal = find.text('Configurer mon parcours personnel');
    await tester.ensureVisible(personal);
    await tester.pumpAndSettle();
    await tester.tap(personal);
    await tester.pumpAndSettle();
    expect(find.text('Configure ton parcours'), findsOneWidget);
    expect(find.byType(TextFormField), findsWidgets);
  });

  testWidgets('direct onboarding with no local session cannot choose Campus',
      (tester) async {
    final store = _Store()..session = null;
    final repo = _ProfileRepository();
    final router = _router(initial: '/onboarding');
    addTearDown(router.dispose);
    await tester.pumpWidget(_app(router, store, repo));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Accéder à mon université'));
    await tester.pumpAndSettle();
    expect(find.text('SIGN-IN'), findsOneWidget);
    expect(find.text('Mon université'), findsNothing);
    expect(repo.writes, 0);
  });
  testWidgets(
      'narrow phone student can still fill and save a personal academic path',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(360, 740));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final store = _Store();
    final repo = _ProfileRepository();
    final router = _router(initial: '/onboarding');
    addTearDown(router.dispose);
    await tester.pumpWidget(_app(router, store, repo));
    await tester.pumpAndSettle();
    final fields = find.byType(TextFormField);
    for (final entry
        in ['Sciences', 'Informatique', 'L1', 'S1'].asMap().entries) {
      final field = fields.at(entry.key);
      await tester.ensureVisible(field);
      await tester.pumpAndSettle();
      await tester.enterText(field, entry.value);
    }
    final next = find.widgetWithText(FilledButton, 'Continuer');
    await tester.ensureVisible(next);
    await tester.pumpAndSettle();
    expect(next.hitTestable(), findsOneWidget);
    await tester.tap(next);
    await tester.pumpAndSettle();
    expect(find.text('PERSONAL HOME'), findsOneWidget);
    expect(repo.writes, 1);
    expect(repo.saved?.faculty, 'Sciences');
  });
}
