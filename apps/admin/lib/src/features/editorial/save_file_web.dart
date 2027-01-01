import 'dart:js_interop';
import 'dart:typed_data';

import 'package:web/web.dart' as web;

/// Lets the reviewer keep a copy to read it or hide a name and a mark.
Future<void> saveFile(String name, Uint8List bytes) async {
  final url = web.URL.createObjectURL(web.Blob([bytes.toJS].toJS));
  web.HTMLAnchorElement()
    ..href = url
    ..download = name
    ..click();
  web.URL.revokeObjectURL(url);
}
