import 'package:edunova/src/core/theme/edunova_theme.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('regular French interface uses a bundled font and license', () async {
    for (final theme in [EduNovaTheme.light, EduNovaTheme.dark]) {
      expect(theme.textTheme.bodyMedium?.fontFamily, 'Roboto');
      expect(theme.textTheme.titleLarge?.fontFamily, 'Roboto');
    }
    for (final name in [
      'Roboto-Regular.ttf',
      'Roboto-Medium.ttf',
      'Roboto-Bold.ttf',
      'Roboto-Black.ttf',
      'Roboto-Italic.ttf',
      'Roboto-BoldItalic.ttf',
    ]) {
      expect((await rootBundle.load('assets/fonts/$name')).lengthInBytes,
          greaterThan(1000));
    }
    expect(
      await rootBundle.loadString('assets/fonts/Roboto_LICENSE.txt'),
      contains('Apache License'),
    );
  });
}
