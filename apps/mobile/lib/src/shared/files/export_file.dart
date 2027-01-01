import 'dart:typed_data';

import 'export_file_native.dart'
    if (dart.library.js_interop) 'export_file_web.dart' as platform;

/// Hands a PDF or an Excel file, already received from the server, to the place
/// the person chooses. It is never kept in application storage.
Future<bool> exportFile(String name, Uint8List bytes) {
  final pdf = name.endsWith('.pdf');
  final start = pdf ? '%PDF-' : 'PK';
  if (!RegExp(r'^[A-Za-z0-9_-]{1,80}\.(pdf|xlsx)$').hasMatch(name) ||
      bytes.length <= start.length ||
      String.fromCharCodes(bytes.take(start.length)) != start) {
    throw FormatException(pdf ? 'Reçu PDF invalide.' : 'Fichier invalide.');
  }
  return platform.exportFile(name, bytes);
}
