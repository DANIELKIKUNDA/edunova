import 'package:edunova/src/core/di/providers.dart';
import 'package:edunova/src/features/academic_profile/application/academic_profile_repository.dart';
import 'package:edunova/src/features/academic_profile/domain/academic_profile.dart';
import 'package:edunova/src/features/onboarding/presentation/onboarding_page.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

class _Repository implements AcademicProfileRepository {
  int attempts = 0;
  AcademicProfile? saved;

  @override
  Future<AcademicProfile?> getActive() async => null;

  @override
  Stream<AcademicProfile?> watchActive() => Stream.value(saved);

  @override
  Future<void> save(AcademicProfile profile) async {
    if (++attempts == 1) throw StateError('disk unavailable');
    saved = profile;
  }
}

void main() {
  testWidgets('profile save failure does not trap or erase the form', (tester) async {
    // This test isolates save/retry behavior, not viewport scrolling.
    // The form plus the inline retry message must fit without clipping.
    await tester.binding.setSurfaceSize(const Size(800, 1000));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final repository = _Repository();
    final router = GoRouter(initialLocation: '/onboarding', routes: [
      GoRoute(path: '/onboarding', builder: (_, __) => const OnboardingPage()),
      GoRoute(path: '/home', builder: (_, __) => const Scaffold(body: Text('HOME'))),
    ]);
    addTearDown(router.dispose);
    await tester.pumpWidget(ProviderScope(overrides: [
      academicProfileRepositoryProvider.overrideWithValue(repository),
    ], child: MaterialApp.router(routerConfig: router)));
    await tester.pumpAndSettle();
    final fields = find.byType(TextFormField);
    await tester.enterText(fields.at(0), 'Sciences');
    await tester.enterText(fields.at(1), 'Informatique');
    await tester.enterText(fields.at(2), 'Licence 1');
    await tester.enterText(fields.at(3), 'Semestre 1');
    await tester.testTextInput.receiveAction(TextInputAction.done);
    final submit = find.widgetWithText(FilledButton, 'Continuer');
    await tester.ensureVisible(submit);
    await tester.pumpAndSettle();
    expect(submit.hitTestable(), findsOneWidget);
    await tester.tap(submit);
    await tester.pumpAndSettle();
    expect(repository.attempts, 1);
    expect(find.text('Impossible d’enregistrer le parcours. Réessayez.'), findsOneWidget);
    expect(find.text('Sciences'), findsOneWidget);
    expect(tester.widget<FilledButton>(submit).onPressed, isNotNull);
    await tester.ensureVisible(submit);
    await tester.pumpAndSettle();
    expect(submit.hitTestable(), findsOneWidget);
    await tester.tap(submit);
    await tester.pumpAndSettle();
    expect(find.text('HOME'), findsOneWidget);
    expect(repository.saved?.faculty, 'Sciences');
    expect(repository.attempts, 2);
  });
}
