import 'dart:io';
import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';

/// Lets the reviewer keep a copy to read it or hide a name and a mark.
Future<void> saveFile(String name, Uint8List bytes) async {
  final path = await FilePicker.platform.saveFile(fileName: name, bytes: bytes);
  // Desktop only returns the chosen path; phones already wrote the bytes.
  if (path != null && !Platform.isAndroid && !Platform.isIOS) {
    await File(path).writeAsBytes(bytes);
  }
}
