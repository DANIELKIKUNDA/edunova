import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:uuid/uuid.dart';

import '../../../core/di/providers.dart';
import '../../pedagogy/application/local_quiz_evaluator.dart';
import '../../pedagogy/domain/pedagogy.dart';

/// Timed mock exam built from the course's own validated questions.
///
/// Answers stay hidden until the student hands in the paper, like a real
/// exam. Results are saved locally (question results, answers and the attempt)
/// so mistakes feed "Mes erreurs" and the progress screens, even offline.
class ExamSimulatorPage extends ConsumerStatefulWidget {
  const ExamSimulatorPage({super.key, required this.courseId, this.title = 'Examen blanc'});

  final String courseId;
  final String title;

  static const maxQuestions = 20;
  static const secondsPerQuestion = 90;

  @override
  ConsumerState<ExamSimulatorPage> createState() => _ExamSimulatorPageState();
}

class _ExamAnswer {
  final Set<String> optionIds = <String>{};
  String text = '';
  bool get isEmpty => optionIds.isEmpty && text.trim().isEmpty;
}

class _ExamSimulatorPageState extends ConsumerState<ExamSimulatorPage> {
  String _attemptId = const Uuid().v4();
  final Map<String, _ExamAnswer> _answers = {};
  final Set<int> _flagged = <int>{};
  final TextEditingController _textController = TextEditingController();
  final ScrollController _paperScroll = ScrollController();
  List<StudyQuizQuestion>? _paper;
  DateTime? _startedAt;
  Timer? _timer;
  Duration _remaining = Duration.zero;
  int _index = 0;
  bool _submitting = false;
  String? _error;
  _ExamResult? _result;

  @override
  void dispose() {
    _timer?.cancel();
    _textController.dispose();
    _paperScroll.dispose();
    super.dispose();
  }

  void _start(List<StudyQuizQuestion> questions) {
    final shuffled = [...questions]..shuffle(math.Random());
    final selected = shuffled.take(ExamSimulatorPage.maxQuestions).toList(growable: false);
    setState(() {
      _attemptId = const Uuid().v4();
      _paper = selected;
      _startedAt = DateTime.now();
      _remaining = Duration(seconds: selected.length * ExamSimulatorPage.secondsPerQuestion);
      _index = 0;
      _answers
        ..clear()
        ..addEntries(selected.map((q) => MapEntry(q.id, _ExamAnswer())));
      _flagged.clear();
      _result = null;
      _error = null;
      _textController.clear();
    });
    _timer?.cancel();
    _timer = Timer.periodic(const Duration(seconds: 1), (_) {
      if (!mounted) return;
      if (_remaining.inSeconds <= 1) {
        _timer?.cancel();
        setState(() => _remaining = Duration.zero);
        _submit(timeUp: true);
        return;
      }
      setState(() => _remaining -= const Duration(seconds: 1));
    });
  }

  void _goTo(int index) {
    final paper = _paper;
    if (paper == null) return;
    setState(() {
      _index = index.clamp(0, paper.length - 1);
      _textController.text = _answers[paper[_index].id]!.text;
    });
    // Each question starts at the top, so the student sees its number and prompt first.
    if (_paperScroll.hasClients) _paperScroll.jumpTo(0);
  }

  void _toggleFlag() {
    setState(() {
      if (!_flagged.remove(_index)) _flagged.add(_index);
    });
  }

  Future<void> _submit({bool timeUp = false}) async {
    final paper = _paper;
    final startedAt = _startedAt;
    if (paper == null || startedAt == null || _submitting || _result != null) return;
    _timer?.cancel();
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      final evaluator = ref.read(localQuizEvaluatorProvider);
      final repo = ref.read(pedagogyRepositoryProvider);
      final now = DateTime.now();
      final corrections = <_Correction>[];
      for (final question in paper) {
        final answer = _answers[question.id]!;
        final evaluation = answer.isEmpty
            ? const LocalAnswerEvaluation(correct: false, score: 0)
            : evaluator.evaluate(
                question: question,
                selectedOptionIds: answer.optionIds,
                textValue: answer.text,
                numericValue: double.tryParse(answer.text.trim().replaceAll(',', '.')),
              );
        corrections.add(_Correction(question, answer.isEmpty, evaluation));
        await repo.recordQuestionResult(questionId: question.id, courseId: question.courseId, correct: evaluation.correct, at: now);
        await repo.saveQuizAnswer(
          id: const Uuid().v4(),
          attemptId: _attemptId,
          questionId: question.id,
          answerJson: jsonEncode({
            'mode': 'exam',
            'selectedOptionIds': answer.optionIds.toList(growable: false),
            'textValue': answer.text.trim().isEmpty ? null : answer.text.trim(),
          }),
          isCorrect: evaluation.correct,
          score: evaluation.score,
          answeredAt: now,
        );
      }
      final correct = corrections.where((c) => c.evaluation.correct).length;
      await repo.saveQuizAttempt(
        id: _attemptId,
        courseId: widget.courseId,
        scorePercent: paper.isEmpty ? 0 : (correct / paper.length * 100).round(),
        totalQuestions: paper.length,
        correctQuestions: correct,
        startedAt: startedAt,
        completedAt: now,
      );
      if (!mounted) return;
      setState(() => _result = _ExamResult(corrections: corrections, correct: correct, timeUp: timeUp, duration: now.difference(startedAt)));
    } catch (error) {
      if (mounted) setState(() => _error = 'Copie non enregistrée : $error');
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<void> _confirmSubmit() async {
    final paper = _paper;
    if (paper == null) return;
    final unanswered = paper.where((q) => _answers[q.id]!.isEmpty).length;
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Remettre la copie ?'),
        content: Text(unanswered == 0
            ? 'Toutes les questions ont une réponse. La correction s’affichera tout de suite.'
            : unanswered == 1
                ? '1 question sans réponse sera comptée comme fausse.'
                : '$unanswered questions sans réponse seront comptées comme fausses.'),
        actions: [
          TextButton(onPressed: () => Navigator.of(context).pop(false), child: const Text('Continuer l’examen')),
          FilledButton(onPressed: () => Navigator.of(context).pop(true), child: const Text('Remettre')),
        ],
      ),
    );
    if (ok == true) await _submit();
  }

  @override
  Widget build(BuildContext context) {
    final questions = ref.watch(courseQuestionsProvider(widget.courseId));
    final paper = _paper;
    final result = _result;
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.title),
        actions: [
          if (paper != null && result == null)
            Padding(
              padding: const EdgeInsets.only(right: 12),
              child: Chip(
                avatar: const Icon(Icons.timer_outlined, size: 18),
                label: Text(_clock(_remaining), semanticsLabel: 'Temps restant ${_clock(_remaining)}'),
              ),
            ),
        ],
      ),
      body: SafeArea(
        child: questions.when(
          loading: () => const Center(child: CircularProgressIndicator()),
          error: (e, _) => _Message(icon: Icons.error_outline_rounded, title: 'Questions indisponibles', body: '$e'),
          data: (items) {
            if (result != null) {
              return _ResultView(result: result, onRetry: () => _start(items), onClose: () => Navigator.of(context).maybePop());
            }
            if (paper == null) {
              return _Intro(count: math.min(items.length, ExamSimulatorPage.maxQuestions), onStart: items.isEmpty ? null : () => _start(items));
            }
            return _paperView(context, paper);
          },
        ),
      ),
    );
  }

  Widget _paperView(BuildContext context, List<StudyQuizQuestion> paper) {
    final question = paper[_index];
    final answer = _answers[question.id]!;
    final wide = MediaQuery.sizeOf(context).width >= 900;
    final body = ListView(controller: _paperScroll, padding: const EdgeInsets.all(20), children: [
      LinearProgressIndicator(value: (_index + 1) / paper.length, semanticsLabel: 'Progression de l’examen'),
      const SizedBox(height: 16),
      Text('Question ${_index + 1} sur ${paper.length}', style: const TextStyle(fontWeight: FontWeight.w700)),
      const SizedBox(height: 10),
      Text(question.prompt, style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w800)),
      const SizedBox(height: 16),
      ..._answerInput(question, answer),
      if (_error != null) Padding(padding: const EdgeInsets.only(top: 12), child: Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error))),
      const SizedBox(height: 16),
      Wrap(spacing: 10, runSpacing: 10, children: [
        OutlinedButton.icon(
          onPressed: _index == 0 ? null : () => _goTo(_index - 1),
          icon: const Icon(Icons.arrow_back),
          label: const Text('Précédente'),
        ),
        OutlinedButton.icon(
          onPressed: _toggleFlag,
          icon: Icon(_flagged.contains(_index) ? Icons.flag : Icons.outlined_flag),
          label: const Text('À revoir'),
        ),
        if (_index + 1 < paper.length)
          FilledButton.icon(onPressed: () => _goTo(_index + 1), icon: const Icon(Icons.arrow_forward), label: const Text('Question suivante'))
        else
          FilledButton.icon(onPressed: _submitting ? null : _confirmSubmit, icon: const Icon(Icons.task_alt), label: const Text('Remettre ma copie')),
      ]),
      if (!wide) ...[const SizedBox(height: 20), _palette(context, paper)],
      const SizedBox(height: 20),
      const Text('Les réponses restent cachées jusqu’à la remise · sauvegarde locale · fonctionne hors connexion', textAlign: TextAlign.center),
    ]);
    if (!wide) return body;
    return Row(children: [
      Expanded(child: body),
      SizedBox(width: 300, child: Padding(padding: const EdgeInsets.all(18), child: _palette(context, paper))),
    ]);
  }

  List<Widget> _answerInput(StudyQuizQuestion question, _ExamAnswer answer) {
    switch (question.kind) {
      case QuizQuestionKind.singleChoice:
      case QuizQuestionKind.trueFalse:
        return [
          for (final option in question.options)
            Card(
              child: ListTile(
                leading: Icon(answer.optionIds.contains(option.id) ? Icons.radio_button_checked : Icons.radio_button_unchecked),
                title: Text(option.text),
                selected: answer.optionIds.contains(option.id),
                onTap: () => setState(() {
                  answer.optionIds
                    ..clear()
                    ..add(option.id);
                }),
              ),
            ),
        ];
      case QuizQuestionKind.multipleChoice:
        return [
          const Text('Plusieurs réponses possibles.'),
          for (final option in question.options)
            Card(
              child: CheckboxListTile(
                value: answer.optionIds.contains(option.id),
                title: Text(option.text),
                onChanged: (value) => setState(() {
                  if (value == true) {
                    answer.optionIds.add(option.id);
                  } else {
                    answer.optionIds.remove(option.id);
                  }
                }),
              ),
            ),
        ];
      case QuizQuestionKind.numeric:
      case QuizQuestionKind.freeText:
        final numeric = question.kind == QuizQuestionKind.numeric;
        return [
          TextField(
            controller: _textController,
            keyboardType: numeric ? const TextInputType.numberWithOptions(decimal: true, signed: true) : TextInputType.text,
            decoration: InputDecoration(labelText: numeric ? 'Ta réponse (nombre)' : 'Ta réponse'),
            onChanged: (value) => setState(() => answer.text = value),
          ),
        ];
    }
  }

  Widget _palette(BuildContext context, List<StudyQuizQuestion> paper) {
    final answered = paper.where((q) => !_answers[q.id]!.isEmpty).length;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
          Text('Navigation', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800)),
          const SizedBox(height: 4),
          Text('$answered répondue(s) · ${_flagged.length} à revoir'),
          const SizedBox(height: 12),
          Wrap(spacing: 8, runSpacing: 8, children: [
            for (var i = 0; i < paper.length; i++)
              ChoiceChip(
                label: Text('${i + 1}', semanticsLabel: 'Question ${i + 1}'),
                avatar: _flagged.contains(i)
                    ? const Icon(Icons.flag, size: 14)
                    : (_answers[paper[i].id]!.isEmpty ? null : const Icon(Icons.check, size: 14)),
                selected: i == _index,
                onSelected: (_) => _goTo(i),
              ),
          ]),
          const SizedBox(height: 12),
          SizedBox(
            width: double.infinity,
            child: FilledButton.tonalIcon(
              onPressed: _submitting ? null : _confirmSubmit,
              icon: const Icon(Icons.task_alt),
              label: const Text('Vérifier et remettre'),
            ),
          ),
        ]),
      ),
    );
  }

  static String _clock(Duration d) {
    final minutes = d.inMinutes.toString().padLeft(2, '0');
    final seconds = (d.inSeconds % 60).toString().padLeft(2, '0');
    return '$minutes:$seconds';
  }
}

class _Correction {
  const _Correction(this.question, this.unanswered, this.evaluation);
  final StudyQuizQuestion question;
  final bool unanswered;
  final LocalAnswerEvaluation evaluation;

  String get details {
    final lines = <String>[];
    if (unanswered) lines.add('Sans réponse.');
    final expected = question.correctOptionIds.toSet();
    if (expected.isNotEmpty) {
      lines.add('Bonne réponse : ${question.options.where((o) => expected.contains(o.id)).map((o) => o.text).join(' · ')}');
    }
    if (question.explanation.trim().isNotEmpty) lines.add(question.explanation.trim());
    return lines.join('\n');
  }
}

class _ExamResult {
  const _ExamResult({required this.corrections, required this.correct, required this.timeUp, required this.duration});
  final List<_Correction> corrections;
  final int correct;
  final bool timeUp;
  final Duration duration;
  int get total => corrections.length;
  int get percent => total == 0 ? 0 : (correct / total * 100).round();
}

class _Intro extends StatelessWidget {
  const _Intro({required this.count, required this.onStart});
  final int count;
  final VoidCallback? onStart;

  @override
  Widget build(BuildContext context) {
    if (onStart == null) {
      return const _Message(
        icon: Icons.quiz_outlined,
        title: 'Pas encore de questions',
        body: 'L’examen blanc utilise les questions validées de ce cours. Elles apparaîtront ici dès qu’elles seront disponibles.',
      );
    }
    final minutes = (count * ExamSimulatorPage.secondsPerQuestion / 60).ceil();
    return ListView(padding: const EdgeInsets.all(24), children: [
      const Icon(Icons.assignment_outlined, size: 56),
      const SizedBox(height: 16),
      Text('Examen blanc', textAlign: TextAlign.center, style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w900)),
      const SizedBox(height: 10),
      Text('$count questions tirées au hasard · $minutes min', textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleMedium),
      const SizedBox(height: 10),
      const Text(
        'Comme le jour de l’examen : pas de correction pendant l’épreuve, tu peux marquer des questions à revoir, et la copie est remise automatiquement à la fin du temps.',
        textAlign: TextAlign.center,
      ),
      const SizedBox(height: 24),
      FilledButton.icon(onPressed: onStart, icon: const Icon(Icons.play_arrow_rounded), label: const Text('Commencer l’examen')),
    ]);
  }
}

class _ResultView extends StatelessWidget {
  const _ResultView({required this.result, required this.onRetry, required this.onClose});
  final _ExamResult result;
  final VoidCallback onRetry;
  final VoidCallback onClose;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return ListView(padding: const EdgeInsets.all(20), children: [
      Text('${result.percent} %', textAlign: TextAlign.center, style: Theme.of(context).textTheme.displaySmall?.copyWith(fontWeight: FontWeight.w900)),
      Text('${result.correct} bonne(s) réponse(s) sur ${result.total} · ${result.duration.inMinutes} min', textAlign: TextAlign.center),
      if (result.timeUp)
        const Padding(
          padding: EdgeInsets.only(top: 6),
          child: Text('Temps écoulé : la copie a été remise automatiquement.', textAlign: TextAlign.center),
        ),
      const SizedBox(height: 8),
      const Text('Les questions manquées rejoignent « Mes erreurs » pour être retravaillées.', textAlign: TextAlign.center),
      const SizedBox(height: 16),
      Wrap(alignment: WrapAlignment.center, spacing: 10, runSpacing: 10, children: [
        FilledButton.icon(onPressed: onRetry, icon: const Icon(Icons.refresh), label: const Text('Nouvel examen')),
        OutlinedButton(onPressed: onClose, child: const Text('Terminer')),
      ]),
      const SizedBox(height: 20),
      Text('Correction', style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w900)),
      const SizedBox(height: 8),
      for (var i = 0; i < result.corrections.length; i++)
        Card(
          child: ListTile(
            leading: Icon(
              result.corrections[i].evaluation.correct ? Icons.check_circle_rounded : Icons.cancel_rounded,
              color: result.corrections[i].evaluation.correct ? scheme.primary : scheme.error,
            ),
            title: Text('${i + 1}. ${result.corrections[i].question.prompt}'),
            subtitle: Text(result.corrections[i].details),
          ),
        ),
    ]);
  }
}

class _Message extends StatelessWidget {
  const _Message({required this.icon, required this.title, required this.body});
  final IconData icon;
  final String title;
  final String body;

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Icon(icon, size: 48),
            const SizedBox(height: 12),
            Text(title, textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w800)),
            const SizedBox(height: 8),
            Text(body, textAlign: TextAlign.center),
          ]),
        ),
      );
}
