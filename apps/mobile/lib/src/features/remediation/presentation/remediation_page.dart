import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/di/providers.dart';
import '../../analytics/domain/analytics.dart';
import '../../pedagogy/domain/pedagogy.dart';

/// "Mes erreurs" across every course: the questions the student missed and
/// has not yet answered correctly again, read from the local error ledger.
class RemediationPage extends ConsumerWidget {
  const RemediationPage({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final snapshot = ref.watch(analyticsSnapshotProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('Réparer mes lacunes')),
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: () async => ref.invalidate(analyticsSnapshotProvider),
          child: snapshot.when(
            loading: () => const Center(child: CircularProgressIndicator()),
            error: (e, _) => _Info(
              icon: Icons.error_outline_rounded,
              title: 'Erreurs indisponibles',
              body: 'Tes données locales restent intactes. Tire vers le bas pour réessayer.',
            ),
            data: (data) {
              final courses = data.courses.where((c) => c.openErrors > 0).toList()
                ..sort((a, b) => b.openErrors.compareTo(a.openErrors));
              if (courses.isEmpty) {
                return _Info(
                  icon: Icons.verified_rounded,
                  title: 'Aucune erreur à reprendre',
                  body: 'Les questions manquées en quiz ou en examen blanc apparaîtront ici jusqu’à ce que tu les réussisses à nouveau.',
                  action: FilledButton.tonalIcon(
                    onPressed: () => context.go('/courses'),
                    icon: const Icon(Icons.menu_book_rounded),
                    label: const Text('Aller à mes cours'),
                  ),
                );
              }
              final total = courses.fold<int>(0, (sum, c) => sum + c.openErrors);
              return ListView(padding: const EdgeInsets.all(18), children: [
                Text('Comprendre l’erreur. Reconstruire. Vérifier.', style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w900)),
                const SizedBox(height: 6),
                Text('$total question${total > 1 ? 's' : ''} à reprendre dans ${courses.length} cours. Une erreur disparaît dès que tu réponds juste à nouveau.'),
                const SizedBox(height: 16),
                for (final course in courses) _CourseErrors(course: course),
              ]);
            },
          ),
        ),
      ),
    );
  }
}

class _CourseErrors extends ConsumerWidget {
  const _CourseErrors({required this.course});
  final CourseAnalyticsSignal course;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final errors = ref.watch(courseErrorsProvider(course.courseId)).valueOrNull ?? const <LearningError>[];
    final questions = ref.watch(courseQuestionsProvider(course.courseId)).valueOrNull ?? const <StudyQuizQuestion>[];
    final promptById = {for (final q in questions) q.id: q.prompt};
    final title = Uri.encodeComponent(course.title);
    return Card(
      margin: const EdgeInsets.only(bottom: 14),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Expanded(child: Text(course.title, style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 18))),
            Chip(label: Text('${course.openErrors} à reprendre')),
          ]),
          if (course.daysToNextAssessment != null)
            Text(course.daysToNextAssessment == 0 ? 'Évaluation aujourd’hui' : 'Évaluation dans ${course.daysToNextAssessment} jour(s)'),
          const SizedBox(height: 8),
          for (final error in errors.take(3))
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.error_outline_rounded),
              title: Text(promptById[error.questionId] ?? 'Question du cours', maxLines: 2, overflow: TextOverflow.ellipsis),
              subtitle: Text('Ratée ${error.failureCount} fois · dernière fois le ${error.lastFailedAt.day}/${error.lastFailedAt.month}'),
            ),
          if (errors.length > 3) Text('… et ${errors.length - 3} autre(s)'),
          const SizedBox(height: 8),
          Wrap(spacing: 10, runSpacing: 10, children: [
            FilledButton.icon(
              onPressed: () => context.push('/study/${course.courseId}/quiz?title=$title'),
              icon: const Icon(Icons.replay_rounded),
              label: const Text('Refaire un quiz'),
            ),
            OutlinedButton.icon(
              onPressed: () => context.push('/study/${course.courseId}?title=$title'),
              icon: const Icon(Icons.menu_book_rounded),
              label: const Text('Revoir le cours'),
            ),
          ]),
        ]),
      ),
    );
  }
}

class _Info extends StatelessWidget {
  const _Info({required this.icon, required this.title, required this.body, this.action});
  final IconData icon;
  final String title;
  final String body;
  final Widget? action;

  @override
  Widget build(BuildContext context) => ListView(padding: const EdgeInsets.all(28), children: [
        const SizedBox(height: 40),
        Icon(icon, size: 52),
        const SizedBox(height: 14),
        Text(title, textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w800)),
        const SizedBox(height: 8),
        Text(body, textAlign: TextAlign.center),
        if (action != null) ...[const SizedBox(height: 18), Center(child: action!)],
      ]);
}
