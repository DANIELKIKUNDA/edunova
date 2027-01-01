import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:edunova/src/core/di/providers.dart';
import 'package:edunova/src/features/identity/application/session_store.dart';
import 'package:edunova/src/features/identity/domain/auth_session.dart';
import 'package:edunova/src/features/onboarding/presentation/bootstrap_page.dart';

class _EmptyStore implements SessionStore {
  @override
  Future<AuthSession?> read() async => null;
  @override
  Future<void> save(AuthSession session) async {}
  @override
  Future<void> clear() async {}
}

void main() {
  testWidgets('a brand-new installation opens the sign-in screen, not an error', (tester) async {
    final router = GoRouter(initialLocation: '/bootstrap', routes: [
      GoRoute(path: '/bootstrap', builder: (_, __) => const BootstrapPage()),
      GoRoute(path: '/login', builder: (_, __) => const Scaffold(body: Text('SIGN-IN SCREEN'))),
      GoRoute(path: '/onboarding', builder: (_, __) => const Scaffold(body: Text('ONBOARDING'))),
    ]);
    await tester.pumpWidget(ProviderScope(
      overrides: [sessionStoreProvider.overrideWithValue(_EmptyStore())],
      child: MaterialApp.router(routerConfig: router),
    ));
    for (var i = 0; i < 5; i++) {
      await tester.pump(const Duration(milliseconds: 50));
    }
    expect(find.text('SIGN-IN SCREEN'), findsOneWidget);
    expect(find.textContaining('Impossible d’ouvrir'), findsNothing);
  });
}
