import 'pedagogy.dart';

/// The reviewed material of one course, as the team published it.
class StudyPack {
  const StudyPack({required this.summaries, required this.flashcards, required this.questions});
  final List<StudySummary> summaries;
  final List<StudyFlashcard> flashcards;

  /// Choice questions and written ones ([QuizQuestionKind.freeText]).
  final List<StudyQuizQuestion> questions;
}
