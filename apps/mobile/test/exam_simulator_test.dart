import 'package:edunova/src/core/di/providers.dart';
import 'package:edunova/src/features/assessment/presentation/exam_simulator_page.dart';
import 'package:edunova/src/features/pedagogy/application/pedagogy_repository.dart';
import 'package:edunova/src/features/pedagogy/domain/pedagogy.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:edunova/src/features/pedagogy/domain/study_pack.dart';
import 'package:flutter_test/flutter_test.dart';

class _RecordingRepository implements PedagogyRepository {
  @override
  Stream<List<StudyQuizQuestion>> watchWrittenQuestions(String courseId) => Stream.value(const []);
  @override
  Future<void> replaceStudyPack(String courseId, StudyPack pack) async {}
  final results = <bool>[];
  final answers = <String>[];
  final attempts = <int>[];

  @override
  Future<void> recordQuestionResult({required String questionId, required String courseId, required bool correct, required DateTime at}) async {
    results.add(correct);
  }

  @override
  Future<void> saveQuizAnswer({
    required String id,
    required String attemptId,
    required String questionId,
    required String answerJson,
    required bool isCorrect,
    required double score,
    required DateTime answeredAt,
  }) async {
    answers.add(questionId);
  }

  @override
  Future<void> saveQuizAttempt({
    required String id,
    required String courseId,
    required int scorePercent,
    required int totalQuestions,
    required int correctQuestions,
    required DateTime startedAt,
    required DateTime completedAt,
  }) async {
    attempts.add(scorePercent);
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => throw UnimplementedError(invocation.memberName.toString());
}

StudyQuizQuestion _question(String id) => StudyQuizQuestion(
      id: id,
      courseId: 'course-1',
      kind: QuizQuestionKind.singleChoice,
      prompt: 'Question $id',
      options: const [QuizOption(id: 'good', text: 'Bonne'), QuizOption(id: 'bad', text: 'Mauvaise')],
      answerJson: '{"correctOptionIds":["good"]}',
      explanation: 'Explication $id',
      difficulty: 1,
      sources: const [],
    );

Future<void> _tapText(WidgetTester tester, String text) async {
  final finder = find.text(text).last;
  await tester.ensureVisible(finder);
  await tester.pumpAndSettle();
  await tester.tap(finder);
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('mock exam hides answers until hand-in, then grades and saves locally', (tester) async {
    final repo = _RecordingRepository();
    await tester.pumpWidget(ProviderScope(
      overrides: [
        pedagogyRepositoryProvider.overrideWithValue(repo),
        courseQuestionsProvider.overrideWith((ref, courseId) => Stream.value([_question('q1'), _question('q2')])),
      ],
      child: const MaterialApp(home: ExamSimulatorPage(courseId: 'course-1')),
    ));
    await tester.pumpAndSettle();

    expect(find.text('2 questions tirées au hasard · 3 min'), findsOneWidget);
    await _tapText(tester, 'Commencer l’examen');
    expect(find.text('Question 1 sur 2'), findsOneWidget);
    expect(find.textContaining('Explication'), findsNothing);

    await _tapText(tester, 'Bonne');
    await _tapText(tester, 'Question suivante');
    expect(find.text('Question 2 sur 2'), findsOneWidget);
    await _tapText(tester, 'Mauvaise');
    await _tapText(tester, 'Remettre ma copie');
    expect(find.text('Remettre la copie ?'), findsOneWidget);
    await _tapText(tester, 'Remettre');

    expect(find.text('50 %'), findsOneWidget);
    expect(find.textContaining('Explication'), findsWidgets);
    expect(repo.results..sort((a, b) => a == b ? 0 : (a ? 1 : -1)), [false, true]);
    expect(repo.answers.length, 2);
    expect(repo.attempts, [50]);
    expect(tester.takeException(), isNull);
  });

  testWidgets('a course without questions explains why the exam cannot start', (tester) async {
    await tester.pumpWidget(ProviderScope(
      overrides: [courseQuestionsProvider.overrideWith((ref, courseId) => Stream.value(const <StudyQuizQuestion>[]))],
      child: const MaterialApp(home: ExamSimulatorPage(courseId: 'empty')),
    ));
    await tester.pumpAndSettle();
    expect(find.text('Pas encore de questions'), findsOneWidget);
  });
}
