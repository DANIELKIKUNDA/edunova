import 'package:edunova/src/features/document_engine/application/detect_sections.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('chapters come from the headings, not from the table of contents', () {
    final headings = headingsFromPages([
      'Sommaire\nCHAPITRE 1 Cellule\nCHAPITRE 2 Tissus\nI. Membrane\nII. Noyau\n1.1 Rôle',
      'CHAPITRE 1 La cellule\nLe corps compte des milliards de cellules.\n3. Une liste ordinaire',
      'CHAPITRE 1 La cellule\nI. La membrane',
      'CHAPITRE 2 Les tissus',
    ]);
    expect(headings.map((h) => '${h.level}:${h.page}:${h.title}'), [
      '1:2:CHAPITRE 1 La cellule',
      '2:3:I. La membrane',
      '1:4:CHAPITRE 2 Les tissus',
    ]);
    final spans = spansOf(headings, 6);
    expect(spans.map((s) => '${s.startPage}-${s.endPage}'), ['2-3', '3-3', '4-6']);
  });
}
