import 'dart:async';
import 'package:edunova/src/core/di/providers.dart';
import 'package:edunova/src/features/pedagogy/application/pedagogy_repository.dart';
import 'package:edunova/src/features/pedagogy/domain/pedagogy.dart';
import 'package:edunova/src/features/pedagogy/presentation/flashcard_session_page.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class _Cards implements PedagogyRepository {
  final cards = [
    for (final id in ['a','b','c'])
      StudyFlashcard(id:id,courseId:'course',front:'Question $id',back:'Réponse $id',difficulty:1,sources:[]),
  ];
  final updates = StreamController<List<StudyFlashcard>>.broadcast();
  final reviewed = <String>[];
  @override Stream<List<StudyFlashcard>> watchDueFlashcards(String courseId, {DateTime? now}) async* {
    yield List.of(cards); yield* updates.stream;
  }
  @override Future<FlashcardReviewState?> getFlashcardState(String flashcardId) async => null;
  @override Future<void> saveFlashcardReview(FlashcardReviewState state, {ReviewRating? rating, FlashcardReviewState? previous, DateTime? reviewedAt}) async {
    reviewed.add(state.flashcardId);
    cards.removeWhere((card)=>card.id==state.flashcardId);
    updates.add(List.of(cards));
  }
  @override dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  testWidgets('due-card list shrinks without skipping the next card', (tester) async {
    final repo = _Cards();
    addTearDown(repo.updates.close);
    await tester.pumpWidget(ProviderScope(overrides:[
      studyPackSyncProvider('course').overrideWith((_) async => true),
      pedagogyRepositoryProvider.overrideWithValue(repo),
    ],child:const MaterialApp(home:FlashcardSessionPage(courseId:'course',title:'Cartes'))));
    await tester.pumpAndSettle();
    for (final id in ['a','b','c']) {
      expect(find.text('Question $id'),findsOneWidget);
      await tester.tap(find.text('Question $id'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Correct'));
      await tester.pumpAndSettle();
    }
    expect(repo.reviewed,['a','b','c']);
    expect(find.text('Révision terminée'),findsOneWidget);
    await tester.pumpWidget(const SizedBox());
  });
}
