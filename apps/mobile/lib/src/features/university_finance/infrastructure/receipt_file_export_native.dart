import 'dart:io';
import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';

Future<bool> exportPdf(String name, Uint8List bytes) async {
  final mobile = Platform.isAndroid || Platform.isIOS;
  // Android/iOS receive bytes and the system document picker writes them.
  // Desktop returns a chosen path; file_picker does not write bytes there.
  final path = await FilePicker.platform.saveFile(
    fileName: name,
    type: FileType.custom,
    allowedExtensions: ['pdf'],
    bytes: mobile ? bytes : null,
  );
  if (path == null || path.isEmpty) return false;
  if (!mobile) {
    // Only write the explicit destination selected in the OS save dialog.
    if (!path.toLowerCase().endsWith('.pdf')) {
      throw const FormatException('Choisissez un fichier PDF.');
    }
    await File(path).writeAsBytes(bytes, flush: true);
  }
  return true;
}
