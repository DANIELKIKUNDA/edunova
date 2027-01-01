import 'dart:async';

import 'package:edunova/src/core/di/providers.dart';
import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/presentation/campus_workspace_page.dart';
import 'package:edunova/src/features/campus/presentation/campus_workspace_providers.dart';
import 'package:edunova/src/features/commerce/domain/combined_access.dart';
import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

class _Reader implements CampusWorkspaceReadPort {
  CampusWorkspaceRole role = CampusWorkspaceRole.owner;
  CampusWorkspaceFailure? failure;
  Completer<CampusWorkspace>? pending;
  int calls = 0;
  CampusWorkspace snapshot(String id) => CampusWorkspace(
        institutionId: id,
        institutionName: 'Institut $id',
        accountId: 'a1',
        role: role,
        unitId: role == CampusWorkspaceRole.facultyAdmin ? 'f1' : null,
        verifiedAt: DateTime(2026, 12, 28, 8, 30),
      );
  @override
  Future<CampusWorkspace> load(String institutionId) async {
    calls++;
    if (pending != null) return pending!.future;
    if (failure != null) throw CampusWorkspaceException(failure!);
    return snapshot(institutionId);
  }
}

GoRouter _router() => GoRouter(
      initialLocation: '/campus/workspace/i1',
      routes: [
        GoRoute(
          path: '/campus/workspace/:institutionId',
          builder: (_, state) => CampusWorkspacePage(
            institutionId: state.pathParameters['institutionId']!,
          ),
        ),
        GoRoute(
          path: '/campus/setup/:institutionId',
          builder: (_, state) => Scaffold(
            body:
                Text('Configuration ${state.pathParameters['institutionId']}'),
          ),
        ),
        GoRoute(
          path: '/campus/courses/:institutionId',
          builder: (_, state) => Scaffold(
            body: Text('Cours ${state.pathParameters['institutionId']}'),
          ),
        ),
        GoRoute(
          path: '/offline-storage',
          builder: (_, __) => Scaffold(
            appBar: AppBar(title: const Text('Hors connexion')),
            body: const Text('Téléchargements personnels'),
          ),
        ),
        GoRoute(
          path: '/campus',
          builder: (_, __) => const Scaffold(body: Text('Mes universités')),
        ),
      ],
    );

Widget _app(
  _Reader reader,
  GoRouter router, {
  double textScale = 1,
}) =>
    ProviderScope(
      overrides: [
        authSessionProvider.overrideWith((ref) async => null),
        campusWorkspaceQueryProvider
            .overrideWithValue(LoadCampusWorkspace(reader)),
        campusCombinedAccessProvider.overrideWith(
          (ref, id) async => const CombinedAccessView(
              personalPremium: false, campusAccess: true),
        ),
      ],
      child: MaterialApp.router(
        routerConfig: router,
        builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context)
              .copyWith(textScaler: TextScaler.linear(textScale)),
          child: child!,
        ),
      ),
    );

Future<void> _viewport(WidgetTester tester, Size size) async {
  await tester.binding.setSurfaceSize(size);
  addTearDown(() async => tester.binding.setSurfaceSize(null));
}

Finder _action(CampusWorkspaceAction action) =>
    find.byKey(ValueKey('campus-action-${action.name}'));

void main() {
  testWidgets(
    'desktop fixed sidebar navigates real institution route and refreshes upon return',
    (tester) async {
      await _viewport(tester, const Size(1280, 900));
      final reader = _Reader();
      final router = _router();
      addTearDown(router.dispose);
      await tester.pumpWidget(_app(reader, router));
      await tester.pumpAndSettle();
      expect(find.text('Institut i1'), findsOneWidget);
      expect(find.text('Responsable de l’établissement'), findsOneWidget);
      final nav = find.byKey(const ValueKey('nav-organization'));
      final top = tester.getTopLeft(nav);
      await tester.tap(nav);
      await tester.pumpAndSettle();
      expect(_action(CampusWorkspaceAction.organization), findsOneWidget);
      expect(tester.getTopLeft(nav), top);
      expect(find.byIcon(Icons.account_tree_outlined), findsWidgets);
      final tile = _action(CampusWorkspaceAction.organization);
      expect(tester.getSize(tile).height, greaterThanOrEqualTo(48));
      final semantics = tester.ensureSemantics();
      await tester.pump();
      final node = tester.getSemantics(tile);
      expect(node.label, 'Organisation académique');
      expect(node.flagsCollection.isButton, isTrue);
      expect(node.getSemanticsData().hasAction(SemanticsAction.tap), isTrue);
      semantics.dispose();
      await tester.tap(tile);
      await tester.pumpAndSettle();
      expect(find.text('Configuration i1'), findsOneWidget);
      expect(reader.calls, 2);
      router.pop();
      await tester.pumpAndSettle();
      expect(find.text('Institut i1'), findsOneWidget);
      expect(reader.calls, 3);
    },
  );

  testWidgets(
    'phone with enlarged text has no overflow and student cannot see admin actions',
    (tester) async {
      await _viewport(tester, const Size(360, 740));
      final reader = _Reader()..role = CampusWorkspaceRole.student;
      final router = _router();
      addTearDown(router.dispose);
      await tester.pumpWidget(_app(reader, router, textScale: 1.6));
      await tester.pumpAndSettle();
      expect(find.text('Institut i1'), findsOneWidget);
      expect(find.text('Étudiant'), findsOneWidget);
      expect(find.text('Organisation'), findsNothing);
      expect(find.text('Licence Campus'), findsNothing);
      await tester.ensureVisible(find.text('Pédagogie'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Pédagogie'));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(_action(CampusWorkspaceAction.courses), findsOneWidget);
      expect(_action(CampusWorkspaceAction.organization), findsNothing);
      expect(
        tester.getSize(_action(CampusWorkspaceAction.courses)).height,
        greaterThanOrEqualTo(48),
      );
      await tester.ensureVisible(_action(CampusWorkspaceAction.courses));
      await tester.pumpAndSettle();
      expect(
          _action(CampusWorkspaceAction.courses).hitTestable(), findsOneWidget);
      await tester.tap(_action(CampusWorkspaceAction.courses));
      await tester.pumpAndSettle();
      expect(find.text('Cours i1'), findsOneWidget);
    },
  );

  testWidgets('on a phone the day comes first and « Moi » last', (tester) async {
    await _viewport(tester, const Size(390, 800));
    final router = _router();
    addTearDown(router.dispose);
    await tester.pumpWidget(_app(_Reader(), router));
    await tester.pumpAndSettle();
    final labels = tester
        .widgetList<NavigationDestination>(find.byType(NavigationDestination))
        .map((d) => d.label)
        .toList();
    expect(labels.first, 'Aujourd’hui');
    expect(labels.last, 'Moi');
    expect(labels.length, lessThanOrEqualTo(5));
    await tester.tap(find.text('Plus'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Finances'));
    await tester.pumpAndSettle();
    expect(_action(CampusWorkspaceAction.finance), findsOneWidget);
    expect(_action(CampusWorkspaceAction.organization), findsNothing);
  });

  testWidgets(
    'a role changed between display and tap cannot open prior admin route',
    (tester) async {
      await _viewport(tester, const Size(1200, 850));
      final reader = _Reader();
      final router = _router();
      addTearDown(router.dispose);
      await tester.pumpWidget(_app(reader, router));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('nav-organization')));
      await tester.pumpAndSettle();
      reader.role = CampusWorkspaceRole.student;
      await tester.tap(_action(CampusWorkspaceAction.organization));
      await tester.pumpAndSettle();
      expect(find.text('Configuration i1'), findsNothing);
      expect(find.text('Étudiant'), findsOneWidget);
      expect(find.textContaining('Vos droits ont changé'), findsOneWidget);
      expect(_action(CampusWorkspaceAction.organization), findsNothing);
    },
  );

  testWidgets(
    'network loss clears institutional data; retry and personal offline route work',
    (tester) async {
      await _viewport(tester, const Size(1200, 850));
      final reader = _Reader();
      final router = _router();
      addTearDown(router.dispose);
      await tester.pumpWidget(_app(reader, router));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('nav-organization')));
      await tester.pumpAndSettle();
      reader.failure = CampusWorkspaceFailure.unavailable;
      await tester.tap(_action(CampusWorkspaceAction.organization));
      await tester.pumpAndSettle();
      expect(find.text('Connexion nécessaire'), findsOneWidget);
      expect(find.text('Institut i1'), findsNothing);
      expect(_action(CampusWorkspaceAction.organization), findsNothing);
      await tester.tap(find.text('Réessayer'));
      await tester.pumpAndSettle();
      expect(find.text('Connexion nécessaire'), findsOneWidget);
      reader.failure = null;
      await tester.tap(find.text('Réessayer'));
      await tester.pumpAndSettle();
      expect(find.text('Institut i1'), findsOneWidget);
      reader.failure = CampusWorkspaceFailure.unavailable;
      await tester.tap(find.byTooltip('Actualiser mes droits'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Mes téléchargements'));
      await tester.pumpAndSettle();
      expect(find.text('Téléchargements personnels'), findsOneWidget);
      expect(find.byType(BackButton), findsOneWidget);
      final callsBeforeReturn = reader.calls;
      reader.failure = null;
      await tester.tap(find.byType(BackButton));
      await tester.pumpAndSettle();
      expect(find.text('Institut i1'), findsOneWidget);
      expect(reader.calls, greaterThan(callsBeforeReturn));
    },
  );

  testWidgets(
    'foreign deep link and background transition expose no tenant context',
    (tester) async {
      final reader = _Reader();
      final router = _router();
      addTearDown(router.dispose);
      await tester.pumpWidget(_app(reader, router));
      await tester.pumpAndSettle();
      expect(find.text('Institut i1'), findsOneWidget);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      await tester.pump();
      expect(find.text('Institut i1'), findsNothing);
      reader.failure = CampusWorkspaceFailure.forbidden;
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pumpAndSettle();
      expect(find.text('Accès institutionnel non autorisé'), findsOneWidget);
      router.go('/campus/workspace/forbidden');
      await tester.pumpAndSettle();
      expect(find.text('Institut forbidden'), findsNothing);
      expect(_action(CampusWorkspaceAction.organization), findsNothing);
    },
  );
  testWidgets(
    'late response from old university never repaints a switched tenant',
    (tester) async {
      final reader = _Reader();
      final first = Completer<CampusWorkspace>();
      reader.pending = first;
      final router = _router();
      addTearDown(router.dispose);
      await tester.pumpWidget(_app(reader, router));
      await tester.pump();
      expect(find.text('Institut i1'), findsNothing);
      final second = Completer<CampusWorkspace>();
      reader.pending = second;
      router.go('/campus/workspace/i2');
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 50));
      second.complete(reader.snapshot('i2'));
      await tester.pumpAndSettle();
      expect(find.text('Institut i2'), findsOneWidget);
      first.complete(reader.snapshot('i1'));
      await tester.pumpAndSettle();
      expect(find.text('Institut i1'), findsNothing);
      expect(find.text('Institut i2'), findsOneWidget);
    },
  );
}
