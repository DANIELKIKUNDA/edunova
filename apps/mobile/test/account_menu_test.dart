import 'package:edunova/src/core/di/providers.dart';
import 'package:edunova/src/features/identity/domain/auth_session.dart';
import 'package:edunova/src/shared/presentation/edunova_shell.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

Future<void> _open(WidgetTester tester, Size size) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  final paths = ['/home', '/courses', '/revision', '/calendar', '/profile'];
  final router = GoRouter(initialLocation: '/home', routes: [
    StatefulShellRoute.indexedStack(
        builder: (_, __, shell) => EduNovaShell(navigationShell: shell),
        branches: [
          for (final path in paths)
            StatefulShellBranch(routes: [
              GoRoute(path: path, builder: (_, __) => Text('page $path'))
            ])
        ])
  ]);
  addTearDown(router.dispose);
  await tester.pumpWidget(ProviderScope(overrides: [
    authSessionProvider.overrideWith((ref) async => AuthSession(
        accountId: 'a',
        displayName: 'Grâce Fictive',
        accessToken: 't',
        refreshToken: 'r',
        expiresAt: DateTime(2030))),
  ], child: MaterialApp.router(routerConfig: router)));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('on a computer the account sits just above the signature',
      (tester) async {
    await _open(tester, const Size(1400, 900));
    expect(find.text('Moi'), findsNothing);
    final account = tester.getRect(find.text('Grâce Fictive'));
    final signature = tester.getRect(find.text('From Volcano Tech'));
    expect(account.bottom, lessThan(signature.top));
    expect(account.top, greaterThan(700));
    await tester.tap(find.text('Grâce Fictive'));
    await tester.pumpAndSettle();
    for (final label in [
      'Mon profil',
      'Préférences',
      'Mot de passe et sécurité',
      'Se déconnecter'
    ]) {
      expect(find.text(label), findsOneWidget);
    }
    await tester.tap(find.text('Mon profil'));
    await tester.pumpAndSettle();
    expect(find.text('page /profile'), findsOneWidget);
  });

  testWidgets('on a phone the last button is Moi', (tester) async {
    await _open(tester, const Size(412, 915));
    final last = tester.widgetList<NavigationDestination>(
        find.byType(NavigationDestination)).last;
    expect(last.label, 'Moi');
    expect(find.text('From Volcano Tech'), findsNothing);
  });
}
