import 'package:edunova/src/core/di/providers.dart';
import 'package:edunova/src/features/audio/application/audio_repository.dart';
import 'package:edunova/src/features/audio/application/scientific_speech_normalizer.dart';
import 'package:edunova/src/features/audio/application/tts_narrator.dart';
import 'package:edunova/src/features/audio/domain/audio.dart';
import 'package:edunova/src/features/audio/infrastructure/device_tts_narrator.dart';
import 'package:edunova/src/features/audio/presentation/audio_summary_page.dart';
import 'package:edunova/src/features/pedagogy/domain/pedagogy.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

const _summaries = [
  StudySummary(id: 'express', courseId: 'course', kind: SummaryKind.express, title: 'Résumé express',
    bodyMarkdown: 'Première phrase', estimatedMinutes: 2, status: ContentReviewStatus.published, sources: []),
  StudySummary(id: 'complete', courseId: 'course', kind: SummaryKind.complete, title: 'Résumé complet',
    bodyMarkdown: 'La température atteint -5°C.', estimatedMinutes: 2, status: ContentReviewStatus.published, sources: []),
];

class _Audio implements AudioRepository {
  final saves = <AudioPlaybackState>[];
  @override Stream<AudioPlaybackState?> watchPlayback(String id) => Stream.value(null);
  @override Future<void> savePlayback(AudioPlaybackState value) async { saves.add(value); }
  @override Stream<List<AudioBookmark>> watchBookmarks(String playbackId) => Stream.value([]);
  @override Future<void> addBookmark(AudioBookmark value) async {}
}
class _Narrator implements TtsNarrator {
  String? spoken;
  int? offset;
  bool fail = false;
  void Function()? completion;
  @override Future<void> initialize() async {}
  @override Future<void> speak(String text, {int startOffset = 0, double rate = 1.0,
    void Function(int start, int end)? onProgress, void Function()? onComplete, void Function()? onError}) async {
    if (fail) throw StateError('voice unavailable');
    spoken = text; offset = startOffset; completion = onComplete;
  }
  @override Future<void> pause() async {}
  @override Future<void> stop() async {}
}
Future<void> _show(WidgetTester tester, String id, _Narrator narrator, _Audio audio) async {
  await tester.binding.setSurfaceSize(const Size(900, 1200));
  addTearDown(() => tester.binding.setSurfaceSize(null));
  await tester.pumpWidget(ProviderScope(overrides: [
      studyPackSyncProvider('course').overrideWith((_) async => true),
      courseSummariesProvider('course').overrideWith((_) => Stream.value(_summaries)),
      entitlementProvider.overrideWith((_) => Stream.value(null)),
      audioRepositoryProvider.overrideWithValue(audio),
      ttsNarratorProvider.overrideWithValue(narrator),
    ], child: MaterialApp(home: AudioSummaryPage(courseId: 'course', summaryId: id))));
  await tester.pumpAndSettle();
}

void main() {
  test('speech preserves negative values and subtraction', () {
    final speech = const ScientificSpeechNormalizer().normalize('# Température\n- Mesure : -5°C. 10 - 3, 2², ≥ 5%.');
    expect(speech, contains('moins 5 degrés Celsius'));
    expect(speech, contains('10 moins 3'));
    expect(speech, contains('2 au carré'));
    expect(speech, contains('supérieur ou égal à 5 pour cent'));
  });
  test('Android voice selection rejects network or undownloaded voices', () {
    final voice = installedFrenchAndroidVoice([
      {'name':'cloud','locale':'fr-FR','network_required':'1','features':''},
      {'name':'missing','locale':'fr-FR','network_required':'0','features':'notInstalled'},
      {'name':'English','locale':'en-US','network_required':'0','features':''},
      {'name':'local','locale':'fr-FR','network_required':'0','features':''},
    ]);
    expect(voice, {'name':'local','locale':'fr-FR'});
    expect(installedFrenchAndroidVoice([{'name':'unverified','locale':'fr-FR'}]), isNull);
  });
  test('bounded speech chunks preserve complete text', () {
    final text = List.filled(600,'phrase française').join(' ');
    final pieces = <String>[];
    var offset = 0;
    while (offset < text.length) {
      final end = speechChunkEnd(text, offset, 320);
      expect(end - offset, inInclusiveRange(1, 320));
      pieces.add(text.substring(offset,end)); offset=end;
    }
    expect(pieces.join(),text);
  });
  testWidgets('chosen complete summary is narrated and can replay', (tester) async {
    final narrator = _Narrator();
    final audio = _Audio();
    await _show(tester, 'complete', narrator, audio);
    expect(find.text('Résumé complet'), findsOneWidget);
    expect(find.text('Résumé express'), findsNothing);
    await tester.tap(find.byIcon(Icons.play_arrow_rounded));
    await tester.pumpAndSettle();
    expect(narrator.spoken, contains('moins 5 degrés Celsius'));
    narrator.completion!();
    await tester.pumpAndSettle();
    expect(audio.saves.last.id, 'summary:complete');
    await tester.tap(find.byIcon(Icons.play_arrow_rounded));
    await tester.pumpAndSettle();
    expect(narrator.offset, 0);
  });
  testWidgets('unknown summary does not silently narrate another', (tester) async {
    final narrator = _Narrator();
    await _show(tester,'missing',narrator,_Audio());
    expect(find.text('Résumé indisponible'), findsOneWidget);
    expect(find.byIcon(Icons.play_arrow_rounded), findsNothing);
  });
  testWidgets('voice failure exposes actionable error', (tester) async {
    final narrator = _Narrator()..fail = true;
    await _show(tester, 'complete', narrator, _Audio());
    await tester.tap(find.byIcon(Icons.play_arrow_rounded));
    await tester.pumpAndSettle();
    expect(find.textContaining('Lecture impossible'), findsOneWidget);
    expect(find.byIcon(Icons.play_arrow_rounded), findsOneWidget);
  });
}
