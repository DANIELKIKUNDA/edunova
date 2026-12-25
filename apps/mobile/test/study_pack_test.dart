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
    expect(pack.questions.first.correctOptionIds, ['2']);
    expect(pack.questions.last.kind, QuizQuestionKind.freeText);
    expect(pack.questions.last.answerPayload['points'], 4);
  });
}
