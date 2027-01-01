import 'dart:io';
import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';

Future<bool> exportFile(String name, Uint8List bytes) async {
  final extension = name.split('.').last;
  final mobile = Platform.isAndroid || Platform.isIOS;
  // Android/iOS receive bytes and the system document picker writes them.
  // Desktop returns a chosen path; file_picker does not write bytes there.
  final path = await FilePicker.platform.saveFile(
    fileName: name,
    type: FileType.custom,
    allowedExtensions: [extension],
    bytes: mobile ? bytes : null,
  );
  if (path == null || path.isEmpty) return false;
  if (!mobile) {
    // Only write the explicit destination selected in the OS save dialog.
    if (!path.toLowerCase().endsWith('.$extension')) {
      throw FormatException('Gardez la terminaison .$extension.');
    }
    await File(path).writeAsBytes(bytes, flush: true);
  }
  return true;
}
