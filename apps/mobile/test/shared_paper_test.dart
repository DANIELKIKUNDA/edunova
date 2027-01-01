import 'package:edunova/src/features/content/domain/personal_document.dart';
import 'package:edunova/src/features/contributions/domain/shared_paper.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('courses, notes and other papers are never offered for sharing', () {
    for (final type in [PersonalDocumentType.course, PersonalDocumentType.notes, PersonalDocumentType.other]) {
      expect(PaperKind.suggestedFor(type), isNull);
    }
    expect(PaperKind.suggestedFor(PersonalDocumentType.exam), PaperKind.exam);
  });
}
