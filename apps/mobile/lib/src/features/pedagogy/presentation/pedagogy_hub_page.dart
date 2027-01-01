import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/di/providers.dart';
import '../domain/pedagogy.dart';

class PedagogyHubPage extends ConsumerWidget {
  const PedagogyHubPage({super.key, required this.courseId, this.title = 'Cours'});

  final String courseId;
  final String title;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final summaries = ref.watch(courseSummariesProvider(courseId));
    final cards = ref.watch(dueFlashcardsProvider(courseId));
    final questions = ref.watch(courseQuestionsProvider(courseId));
    final errors = ref.watch(courseErrorsProvider(courseId));
    final written = ref.watch(writtenQuestionsProvider(courseId));
    final sync = ref.watch(studyPackSyncProvider(courseId));

    return DefaultTabController(
      length: 5,
      child: Scaffold(
        appBar: AppBar(
          title: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(title),
            Text('Espace d’apprentissage', style: Theme.of(context).textTheme.labelMedium),
          ]),
          actions: [
            IconButton(
              tooltip: 'Examen blanc',
              onPressed: () => context.push('/study/$courseId/exam?title=${Uri.encodeComponent('Examen blanc · $title')}'),
              icon: const Icon(Icons.timer_outlined),
            ),
          ],
          bottom: const TabBar(
            isScrollable: true,
            tabs: [
              Tab(text: 'Résumé'),
              Tab(text: 'Flashcards'),
              Tab(text: 'Quiz'),
              Tab(text: 'Questions écrites'),
              Tab(text: 'Mes erreurs'),
            ],
          ),
        ),
        floatingActionButton: FloatingActionButton.extended(
          onPressed: () => context.push('/assistant?courseId=$courseId&subjectDomain=general'),
          icon: const Icon(Icons.psychology_alt_rounded),
          label: const Text('Assistant'),
        ),
        body: Column(children: [
          if (sync.isLoading) const LinearProgressIndicator(),
          if (sync.hasError)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 6, 8, 6),
              child: Row(children: [
                const Icon(Icons.cloud_off_outlined),
                const SizedBox(width: 8),
                const Expanded(child: Text('Mise à jour impossible. Le contenu déjà téléchargé reste accessible.')),
                TextButton(onPressed: () => ref.invalidate(studyPackSyncProvider(courseId)), child: const Text('Réessayer')),
              ]),
            )
          else if (sync.valueOrNull == false)
            const Padding(
              padding: EdgeInsets.all(8),
              child: Text('Aucun contenu pédagogique publié actuellement pour ce cours.'),
            ),
          Expanded(child: TabBarView(children: [
          _SummaryView(value: summaries, courseId: courseId),
          _CountView(
            icon: Icons.style_rounded,
            title: 'Révision espacée',
            subtitle: 'Les cartes difficiles reviennent plus vite. Les notions maîtrisées s’espacent.',
            value: cards,
            label: 'cartes à revoir',
            onStart: () => context.push('/study/$courseId/flashcards?title=${Uri.encodeComponent(title)}'),
          ),
          _CountView(
            icon: Icons.quiz_rounded,
            title: 'Teste ta maîtrise',
            subtitle: 'Questions, correction expliquée et renvoi vers le cours quand une notion bloque.',
            value: questions,
            label: 'questions disponibles',
            onStart: () => context.push('/study/$courseId/quiz?title=${Uri.encodeComponent(title)}'),
          ),
          _WrittenView(value: written),
          _ErrorsView(value: errors),
          ])),
        ]),
      ),
    );
  }
}

class _SummaryView extends StatelessWidget {
  const _SummaryView({required this.value, required this.courseId});
  final AsyncValue<List<StudySummary>> value;
  final String courseId;

  @override
  Widget build(BuildContext context) => value.when(
    loading: () => const Center(child: CircularProgressIndicator()),
    error: (e, _) => _StateCard(icon: Icons.error_outline_rounded, title: 'Résumé indisponible', body: 'Ce contenu n’a pas pu être chargé. Réessaie depuis le cours.'),
    data: (items) {
      if (items.isEmpty) {
        return const _StateCard(
          icon: Icons.auto_awesome_rounded,
          title: 'Aucun résumé préparé',
          body: 'Dès que le cours est analysé, EduNova proposera un résumé express, un résumé complet et les points essentiels.',
        );
      }
      return ListView(
        padding: const EdgeInsets.fromLTRB(18, 18, 18, 40),
        children: items.map((item) => Padding(
          padding: const EdgeInsets.only(bottom: 14),
          child: Card(
            child: Padding(
              padding: const EdgeInsets.all(20),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  _Pill(text: _summaryLabel(item.kind)),
                  const Spacer(),
                  Icon(Icons.schedule_rounded, size: 16, color: Theme.of(context).colorScheme.primary),
                  const SizedBox(width: 5),
                  Text('${item.estimatedMinutes} min'),
                ]),
                const SizedBox(height: 14),
                Text(item.title, style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w900)),
                const SizedBox(height: 10),
                Text(item.bodyMarkdown),
                const SizedBox(height: 16),
                Row(children: [
                  const Icon(Icons.info_outline_rounded, size: 18),
                  const SizedBox(width: 6),
                  // Older downloaded packs may contain fabricated page-one
                  // placeholders. Do not claim verified links for summaries.
                  Expanded(child: Text(item.kind == SummaryKind.complement
                      ? 'Apport complémentaire, hors du document source.'
                      : 'Résumé publié. Consulte le cours original pour vérifier les passages.',
                    style: Theme.of(context).textTheme.labelLarge)),
                  IconButton.filledTonal(onPressed: () => context.push('/audio/$courseId?summaryId=${Uri.encodeQueryComponent(item.id)}'), tooltip: 'Écouter', icon: const Icon(Icons.headphones_rounded)),
                ]),
              ]),
            ),
          ),
        )).toList(growable: false),
      );
    },
  );

  static String _summaryLabel(SummaryKind kind) => switch (kind) {
    SummaryKind.express => 'EXPRESS',
    SummaryKind.complete => 'COMPLET',
    SummaryKind.keyPoints => 'À RETENIR',
    SummaryKind.complement => 'COMPLÉMENT · hors du cours',
  };
}

class _CountView<T> extends StatelessWidget {
  const _CountView({required this.icon, required this.title, required this.subtitle, required this.value, required this.label, required this.onStart});
  final IconData icon;
  final String title;
  final String subtitle;
  final AsyncValue<List<T>> value;
  final String label;
  final VoidCallback onStart;

  @override
  Widget build(BuildContext context) => value.when(
    loading: () => const Center(child: CircularProgressIndicator()),
    error: (e, _) => _StateCard(icon: Icons.error_outline_rounded, title: 'Chargement impossible', body: 'Ce contenu n’a pas pu être chargé. Réessaie depuis le cours.'),
    data: (items) => ListView(
      padding: const EdgeInsets.all(18),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              CircleAvatar(radius: 28, child: Icon(icon, size: 28)),
              const SizedBox(height: 18),
              Text(title, style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w900)),
              const SizedBox(height: 8),
              Text(subtitle),
              const SizedBox(height: 22),
              Text('${items.length}', style: Theme.of(context).textTheme.displaySmall?.copyWith(fontWeight: FontWeight.w900)),
              Text(label),
              const SizedBox(height: 22),
              FilledButton.icon(
                onPressed: items.isEmpty ? null : onStart,
                icon: const Icon(Icons.play_arrow_rounded),
                label: const Text('Commencer'),
              ),
            ]),
          ),
        ),
      ],
    ),
  );
}

class _WrittenView extends StatelessWidget {
  const _WrittenView({required this.value});
  final AsyncValue<List<StudyQuizQuestion>> value;

  @override
  Widget build(BuildContext context) => value.when(
    loading: () => const Center(child: CircularProgressIndicator()),
    error: (e, _) => _StateCard(icon: Icons.error_outline_rounded, title: 'Questions indisponibles', body: 'Ce contenu n’a pas pu être chargé. Réessaie depuis le cours.'),
    data: (items) {
      if (items.isEmpty) {
        return const _StateCard(icon: Icons.edit_note_rounded, title: 'Pas encore de questions écrites', body: 'Elles arriveront comme aux interrogations et aux examens.');
      }
      return ListView(
        padding: const EdgeInsets.all(18),
        children: items.map((item) => Card(
          child: ExpansionTile(
            title: Text(item.prompt, style: const TextStyle(fontWeight: FontWeight.w800)),
            subtitle: Text('${item.answerPayload['points']} points · touche pour voir la réponse'),
            childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
            expandedCrossAxisAlignment: CrossAxisAlignment.start,
            children: [Text(item.explanation)],
          ),
        )).toList(growable: false),
      );
    },
  );
}

class _ErrorsView extends StatelessWidget {
  const _ErrorsView({required this.value});
  final AsyncValue<List<LearningError>> value;

  @override
  Widget build(BuildContext context) => value.when(
    loading: () => const Center(child: CircularProgressIndicator()),
    error: (e, _) => _StateCard(icon: Icons.error_outline_rounded, title: 'Erreurs indisponibles', body: 'Ce contenu n’a pas pu être chargé. Réessaie depuis le cours.'),
    data: (items) {
      if (items.isEmpty) {
        return const _StateCard(icon: Icons.check_circle_rounded, title: 'Aucune erreur ouverte', body: 'Les erreurs retravaillées deux fois avec succès quittent automatiquement cette liste.');
      }
      return ListView(
        padding: const EdgeInsets.all(18),
        children: items.map((item) => Card(
          child: ListTile(
            contentPadding: const EdgeInsets.all(18),
            leading: CircleAvatar(child: Text('${item.failureCount}×')),
            title: Text('Question ${item.questionId}', style: const TextStyle(fontWeight: FontWeight.w800)),
            subtitle: Text('Échec(s) : ${item.failureCount} · récupération : ${item.recoveryStreak}/2'),
            trailing: const Icon(Icons.chevron_right_rounded),
          ),
        )).toList(growable: false),
      );
    },
  );
}

class _StateCard extends StatelessWidget {
  const _StateCard({required this.icon, required this.title, required this.body});
  final IconData icon;
  final String title;
  final String body;

  @override
  Widget build(BuildContext context) => Center(
    child: Padding(
      padding: const EdgeInsets.all(24),
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(28),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            CircleAvatar(radius: 30, child: Icon(icon, size: 30)),
            const SizedBox(height: 16),
            Text(title, textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w900)),
            const SizedBox(height: 8),
            Text(body, textAlign: TextAlign.center),
          ]),
        ),
      ),
    ),
  );
}

class _Pill extends StatelessWidget {
  const _Pill({required this.text});
  final String text;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
    decoration: BoxDecoration(
      color: Theme.of(context).colorScheme.primaryContainer,
      borderRadius: BorderRadius.circular(999),
    ),
    child: Text(text, style: TextStyle(fontWeight: FontWeight.w900, fontSize: 11, color: Theme.of(context).colorScheme.onPrimaryContainer)),
  );
}
