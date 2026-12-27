import 'dart:async';
import 'dart:math' as math;
import 'package:flutter/foundation.dart';
import 'package:flutter_tts/flutter_tts.dart';
import '../application/tts_narrator.dart';

/// FlutterTts exposes Android's network_required and voice features.
Map<String, String>? installedFrenchAndroidVoice(Object? voices) {
  if (voices is! List) return null;
  final candidates = <Map<String, String>>[];
  for (final voice in voices) {
    if (voice is! Map) continue;
    final locale = voice['locale'];
    final name = voice['name'];
    if (locale is! String || name is! String ||
        !(locale.toLowerCase() == 'fr' || locale.toLowerCase().startsWith('fr-')) ||
        voice['network_required'] != '0' ||
        (voice['features']?.toString().contains('notInstalled') ?? true)) {
      continue;
    }
    candidates.add({'name': name, 'locale': locale});
  }
  candidates.sort((a, b) {
    final preference = (a['locale'] == 'fr-FR' ? 0 : 1)
        .compareTo(b['locale'] == 'fr-FR' ? 0 : 1);
    return preference != 0 ? preference : a['name']!.compareTo(b['name']!);
  });
  return candidates.firstOrNull;
}

int speechChunkEnd(String text, int start, int limit) {
  if (limit < 2) throw ArgumentError.value(limit, 'limit');
  final end = math.min(start + limit, text.length);
  if (end == text.length) return end;
  final whitespace = text.lastIndexOf(' ', end - 1);
  if (whitespace > start) return whitespace + 1;
  final previous = text.codeUnitAt(end - 1);
  return previous >= 0xD800 && previous <= 0xDBFF ? end - 1 : end;
}

class DeviceTtsNarrator implements TtsNarrator {
  DeviceTtsNarrator({FlutterTts? tts}) : _tts = tts ?? FlutterTts();
  final FlutterTts _tts;
  bool _ready = false;
  int _generation = 0;
  int _chunkLimit = 1800;
  bool get _android => !kIsWeb && defaultTargetPlatform == TargetPlatform.android;

  @override
  Future<void> initialize() async {
    if (_ready) return;
    if (_android) {
      final voice = installedFrenchAndroidVoice(await _tts.getVoices);
      if (voice == null || await _tts.setVoice(voice) != 1) {
        throw StateError('no_installed_french_voice');
      }
      final limit = await _tts.getMaxSpeechInputLength;
      if (limit != null && limit >= 2) _chunkLimit = math.min(limit, _chunkLimit);
    } else {
      if (await _tts.isLanguageAvailable('fr-FR') != true) throw StateError('french_voice_unavailable');
      await _tts.setLanguage('fr-FR');
    }
    await _tts.awaitSpeakCompletion(true);
    _ready = true;
  }

  @override
  Future<void> speak(String text, {
    int startOffset = 0, double rate = 1.0,
    void Function(int start, int end)? onProgress,
    void Function()? onComplete,
    void Function()? onError,
  }) async {
    final generation = ++_generation;
    await _tts.stop();
    if (generation != _generation) return;
    await initialize();
    if (generation != _generation) return;
    // FlutterTts maps Android's normal rate 1.0 to 0.5.
    final normal = _android || (!kIsWeb && defaultTargetPlatform == TargetPlatform.iOS) ? .5 : 1.0;
    await _tts.setSpeechRate(normal * rate.clamp(.75, 2.0).toDouble());
    if (generation != _generation) return;
    unawaited(_play(text, startOffset.clamp(0, text.length).toInt(),
      generation, onProgress, onComplete, onError));
  }

  Future<void> _play(String text, int offset, int generation,
    void Function(int, int)? onProgress, void Function()? onComplete,
    void Function()? onError,
  ) async {
    try {
      var start = offset;
      while (start < text.length && generation == _generation) {
        final chunkStart = start;
        final end = speechChunkEnd(text, start, _chunkLimit);
        final chunk = text.substring(start, end);
        var failed = false;
        _tts.setErrorHandler((_) { failed = true; });
        _tts.setProgressHandler((_, a, b, __) {
          if (generation != _generation) return;
          onProgress?.call(chunkStart + a.clamp(0, chunk.length).toInt(),
            chunkStart + b.clamp(0, chunk.length).toInt());
        });
        final result = await _tts.speak(chunk);
        if (generation != _generation) return;
        if (failed || result == 0 || result == false) throw StateError('speech_failed');
        onProgress?.call(chunkStart, end);
        start = end;
      }
      if (generation == _generation) onComplete?.call();
    } catch (_) {
      if (generation == _generation) {
        _ready = false;
        onError?.call();
      }
    }
  }

  @override
  Future<void> pause() => stop();
  @override
  Future<void> stop() async { ++_generation; await _tts.stop(); }
}
