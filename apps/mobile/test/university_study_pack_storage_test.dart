import 'package:drift/native.dart';
import 'package:edunova/src/core/database/app_database.dart';
import 'package:edunova/src/features/identity/domain/auth_session.dart';
import 'package:edunova/src/features/identity/infrastructure/secure_session_store.dart';
import 'package:edunova/src/features/pedagogy/domain/pedagogy.dart';
import 'package:edunova/src/features/pedagogy/domain/study_pack.dart';
import 'package:edunova/src/features/pedagogy/infrastructure/drift_pedagogy_repository.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

StudyPack _pack(String course, {int count = 1, bool duplicate = false}) {
  return StudyPack(
    summaries: [
      StudySummary(id: '$course-s', courseId: course, sectionId: 'section',
        kind: SummaryKind.express, title: 'Cours', bodyMarkdown: 'Texte',
        estimatedMinutes: 3, status: ContentReviewStatus.published, sources: const []),
    ],
    flashcards: [
      for (var i = 0; i < count; i++)
        StudyFlashcard(id: '$course-f${duplicate ? 0 : i}', courseId: course,
          sectionId: 'section', front: 'Question $i', back: 'Réponse $i',
          difficulty: 4, sources: const []),
    ],
    questions: [
      for (var i = 0; i < count; i++)
        StudyQuizQuestion(id: '$course-q$i', courseId: course,
          sectionId: 'section', kind: QuizQuestionKind.singleChoice,
          prompt: 'Question $i', options: const [QuizOption(id: 'a', text: 'Réponse')],
          answerJson: '{"correctOptionIds":["a"]}', explanation: 'Explication',
          difficulty: 5, sources: const []),
    ],
  );
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  late AppDatabase db;
  late DriftPedagogyRepository repo;
  setUp(() async {
    FlutterSecureStorage.setMockInitialValues({});
    await SecureSessionStore().save(AuthSession(accountId: 'student',
      displayName: 'Étudiant', accessToken: 'test', refreshToken: 'test',
      expiresAt: DateTime.utc(2030)));
    db = AppDatabase.withExecutor(NativeDatabase.memory());
    repo = DriftPedagogyRepository(db);
  });
  tearDown(() async {
    await db.close();
  });
  test('large real SQLite pack keeps metadata, another course and review history', () async {
    await repo.replaceStudyPack('second', _pack('second'));
    await repo.replaceStudyPack('first', _pack('first', count: 500));
    await repo.saveFlashcardReview(const FlashcardReviewState(flashcardId: 'first-f0',
      repetitions: 2));
    final cards = await repo.watchDueFlashcards('first').first;
    expect(cards, hasLength(500));
    expect(cards.first.difficulty, 4);
    expect(cards.first.sectionId, 'section');
    final questions = await repo.watchQuestions('first').first;
    expect(questions, hasLength(500));
    expect(questions.first.difficulty, 5);
    expect(questions.first.sectionId, 'section');
    expect((await repo.watchSummaries('first').first).single.sectionId, 'section');

    await repo.replaceStudyPack('first', _pack('first', count: 250));
    expect(await repo.watchQuestions('first').first, hasLength(250));
    expect((await repo.getFlashcardState('first-f0'))?.repetitions, 2);
    expect(await repo.watchDueFlashcards('second').first, hasLength(1));
    await repo.replaceStudyPack('first', const StudyPack(summaries: [], flashcards: [], questions: []));
    expect(await repo.watchSummaries('first').first, isEmpty);
    expect(await repo.watchDueFlashcards('first').first, isEmpty);
    expect(await repo.watchQuestions('first').first, isEmpty);
  });
  test('a duplicate ID in a batched update rolls back the entire replacement', () async {
    await repo.replaceStudyPack('first', _pack('first', count: 3));
    await expectLater(repo.replaceStudyPack('first', _pack('first', count: 2, duplicate: true)),
      throwsA(anything));
    expect(await repo.watchDueFlashcards('first').first, hasLength(3));
    expect(await repo.watchQuestions('first').first, hasLength(3));
  });
}
