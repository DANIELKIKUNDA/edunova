import 'package:edunova/src/features/pedagogy/domain/pedagogy.dart';
import 'package:edunova/src/features/pedagogy/infrastructure/api_study_pack_gateway.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('published material becomes choice and written questions', () {
    final pack = studyPackFromJson('c1', {
      'summaries': [{'id': 's', 'kind': 'express', 'title': 'Résumé', 'body': 'Texte', 'minutes': 1}, {'id': 'c', 'kind': 'complement', 'title': 'Complément', 'body': 'Ajout', 'minutes': 1}],
      'flashcards': [],
      'questions': [
        {'id': 'q', 'prompt': '?', 'choices': ['a', 'b', 'c', 'd', 'e'], 'correct_index': 2, 'explanation': '', 'page': 3}
      ],
      'exercises': [{'id': 'e', 'question': 'Expliquez', 'answer': 'Ainsi', 'points': 4, 'page': 1}],
    });
    expect(pack.summaries.map((s) => s.kind), [SummaryKind.express, SummaryKind.complement]);
    expect(pack.summaries.every((s) => s.sources.isEmpty), isTrue);
    expect(pack.questions.first.sources.single.startPage, 3);
    expect(pack.questions.last.sources.single.startPage, 1);
    expect(pack.questions.first.correctOptionIds, ['2']);
    expect(pack.questions.last.kind, QuizQuestionKind.freeText);
    expect(pack.questions.last.answerPayload['points'], 4);
  });
  test('missing and invalid pages do not become fabricated page-one citations', () {
    final pack = studyPackFromJson('c1', {
      'summaries': [
        {'id': 's', 'kind': 'express', 'title': 'Résumé', 'body': 'Texte', 'minutes': 1},
        {'id': 'c', 'kind': 'complement', 'title': 'Complément', 'body': 'Ajout', 'minutes': 1, 'page': 12},
      ],
      'flashcards': [
        {'id': 'a', 'front': 'A', 'back': 'A'},
        {'id': 'b', 'front': 'B', 'back': 'B', 'page': 0},
        {'id': 'c', 'front': 'C', 'back': 'C', 'page': -3},
        {'id': 'd', 'front': 'D', 'back': 'D', 'page': '9'},
        {'id': 'e', 'front': 'E', 'back': 'E', 'page': 9},
      ],
    });
    expect(pack.summaries.every((summary) => summary.sources.isEmpty), isTrue);
    expect(pack.flashcards.take(4).every((card) => card.sources.isEmpty), isTrue);
    expect(pack.flashcards.last.sources.single.startPage, 9);
  });

}
