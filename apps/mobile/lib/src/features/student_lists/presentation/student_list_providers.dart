import 'package:file_picker/file_picker.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/di/providers.dart';
import '../../admissions/presentation/admission_providers.dart';
import '../application/student_list_ports.dart';
import '../domain/student_list.dart';
import '../infrastructure/api_student_lists.dart';

final _api = Provider<ApiStudentLists>(
    (ref) => ApiStudentLists(ref.watch(admissionTransportProvider)));
final studentListQueriesProvider =
    Provider<StudentListQueries>((ref) => ref.watch(_api));
final studentListCommandsProvider =
    Provider<StudentListCommands>((ref) => ref.watch(_api));
final accountClaimsProvider = Provider<AccountClaims>(
    (ref) => ApiAccountClaims(ref.watch(apiClientProvider)));

/// The file is read into memory and never kept by the application.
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
