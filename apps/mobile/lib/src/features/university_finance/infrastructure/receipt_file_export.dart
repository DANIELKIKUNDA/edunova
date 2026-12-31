import 'dart:typed_data';

import 'receipt_file_export_native.dart'
    if (dart.library.js_interop) 'receipt_file_export_web.dart'
    as platform;

/// Only the authenticated receipt PDF already fetched from the server may be
/// exported. Never put its contents, credentials or URL in application storage.
Future<bool> exportReceiptFile(String name, Uint8List bytes) {
  if (!RegExp(r'^[A-Za-z0-9_-]{1,80}\.pdf$').hasMatch(name) ||
      bytes.length < 5 ||
      bytes[0] != 37 ||
      bytes[1] != 80 ||
      bytes[2] != 68 ||
      bytes[3] != 70 ||
      bytes[4] != 45) {
    throw const FormatException('Reçu PDF invalide.');
  }
  return platform.exportPdf(name, bytes);
}
