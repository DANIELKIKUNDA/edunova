import 'dart:typed_data';

import 'package:edunova/src/features/university_finance/infrastructure/receipt_file_export.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  final pdf = Uint8List.fromList('%PDF-1.7'.codeUnits);

  test('receipt export rejects path traversal and unsafe names', () {
    for (final name in ['../receipt.pdf', 'x/y.pdf', 'x\\y.pdf', 'x.html']) {
      expect(() => exportReceiptFile(name, pdf), throwsFormatException);
    }
  });

  test('receipt export rejects non-PDF content before opening picker', () {
    expect(
      () => exportReceiptFile('RCT-example.pdf', Uint8List.fromList([1, 2])),
      throwsFormatException,
    );
    expect(
      () => exportReceiptFile(
        'RCT-example.pdf',
        Uint8List.fromList('not a PDF'.codeUnits),
      ),
      throwsFormatException,
    );
  });
}
