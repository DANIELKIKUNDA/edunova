import 'dart:async';
import 'dart:js_interop';
import 'dart:typed_data';

import 'package:web/web.dart' as web;

/// file_picker 8.3.7 implements pickFiles but not saveFile on Web.
/// Use only an ephemeral in-memory object URL, never an authenticated URL.
Future<bool> exportFile(String name, Uint8List bytes) async {
  final blob = web.Blob(
    <JSAny>[bytes.toJS].toJS,
    web.BlobPropertyBag(
        type: name.endsWith('.pdf')
            ? 'application/pdf'
            : 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
  );
  final url = web.URL.createObjectURL(blob);
  final link = web.HTMLAnchorElement()
    ..href = url
    ..download = name
    ..style.display = 'none';
  try {
    web.document.body!.appendChild(link);
    link.click();
    return true;
  } finally {
    link.remove();
    // Give the browser time to consume the Blob before reclaiming it.
    Timer(const Duration(seconds: 30), () => web.URL.revokeObjectURL(url));
  }
}
