import 'dart:typed_data';

import '../../../shared/files/export_file.dart';

/// Only the authenticated PDF already fetched from the server may be exported.
Future<bool> exportReceiptFile(String name, Uint8List bytes) {
  if (!name.endsWith('.pdf')) {
    throw const FormatException('Reçu PDF invalide.');
  }
  return exportFile(name, bytes);
}
