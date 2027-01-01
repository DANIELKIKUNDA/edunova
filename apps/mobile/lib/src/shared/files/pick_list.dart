import 'package:file_picker/file_picker.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'list_file.dart';

final pickListProvider = Provider<Future<ListFile?> Function()>((ref) {
  return () async {
    final result = await FilePicker.platform.pickFiles(
        withData: true,
        type: FileType.custom,
        allowedExtensions: const ['xlsx', 'csv']);
    final picked = result?.files.firstOrNull, bytes = picked?.bytes;
    return picked == null || bytes == null ? null : ListFile(picked.name, bytes);
  };
});
