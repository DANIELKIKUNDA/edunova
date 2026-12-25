import 'dart:convert';

import 'package:dio/dio.dart';

import '../../../core/network/api_client.dart';
import '../../identity/application/identity_repository.dart';
import '../application/study_pack_gateway.dart';
import '../domain/pedagogy.dart';
import '../domain/study_pack.dart';

class ApiStudyPackGateway implements StudyPackGateway {
  ApiStudyPackGateway({required ApiClient api, required IdentityRepository identity})
      : _api = api,
        _identity = identity;

  final ApiClient _api;
  final IdentityRepository _identity;

  @override
  Future<StudyPack?> fetch(String courseId) async {
    var session = await _identity.currentSession();
    if (session == null) return null;
    if (session.accessExpired) session = await _identity.refresh();
    try {
      final response = await _api.dio.get(
        '/v1/library/courses/$courseId/study-pack',
        options: Options(headers: {'Authorization': 'Bearer ${session.accessToken}'}),
      );
      return studyPackFromJson(courseId, Map<String, dynamic>.from(response.data as Map));
    } on DioException catch (error) {
      if (error.response?.statusCode == 404) return null;
      rethrow;
    }
  }
}

StudyPack studyPackFromJson(String courseId, Map<String, dynamic> json) {
  List<Map<String, dynamic>> rows(String name) =>
      ((json[name] as List?) ?? const []).map((row) => Map<String, dynamic>.from(row as Map)).toList();
  List<SourceReference> source(Map<String, dynamic> row) {
    final page = (row['page'] as int?) ?? 1;
    return [SourceReference(documentId: courseId, chunkId: row['id'] as String, startPage: page, endPage: page)];
  }

  StudyQuizQuestion choice(Map<String, dynamic> row) {
    final choices = (row['choices'] as List).cast<String>();
    return StudyQuizQuestion(
      id: row['id'] as String,
      courseId: courseId,
      kind: QuizQuestionKind.singleChoice,
      prompt: row['prompt'] as String,
      options: [for (var i = 0; i < choices.length; i++) QuizOption(id: '$i', text: choices[i])],
      answerJson: jsonEncode({'correctOptionIds': ['${row['correct_index']}']}),
      explanation: (row['explanation'] ?? '') as String,
      difficulty: 3,
      sources: source(row),
    );
  }

  StudyQuizQuestion written(Map<String, dynamic> row) => StudyQuizQuestion(
        id: row['id'] as String,
        courseId: courseId,
        kind: QuizQuestionKind.freeText,
        prompt: row['question'] as String,
        options: const [],
        answerJson: jsonEncode({'expected': row['answer'], 'points': row['points']}),
        explanation: row['answer'] as String,
        difficulty: 3,
        sources: source(row),
      );

  return StudyPack(
    summaries: [
      for (final row in rows('summaries'))
        StudySummary(
          id: row['id'] as String,
          courseId: courseId,
          kind: switch (row['kind']) {
            'express' => SummaryKind.express,
            'complement' => SummaryKind.complement,
            _ => SummaryKind.complete,
          },
          title: row['title'] as String,
          bodyMarkdown: row['body'] as String,
          estimatedMinutes: row['minutes'] as int,
          status: ContentReviewStatus.published,
          sources: source(row),
        ),
    ],
    flashcards: [
      for (final row in rows('flashcards'))
        StudyFlashcard(
          id: row['id'] as String,
          courseId: courseId,
          front: row['front'] as String,
          back: row['back'] as String,
          difficulty: 3,
          sources: source(row),
        ),
    ],
    questions: [...rows('questions').map(choice), ...rows('exercises').map(written)],
  );
}
