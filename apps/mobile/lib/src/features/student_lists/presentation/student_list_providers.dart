import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/di/providers.dart';
import '../../admissions/presentation/admission_providers.dart';
import '../application/student_list_ports.dart';
import '../infrastructure/api_student_lists.dart';

export '../../../shared/files/pick_list.dart';

final _api = Provider<ApiStudentLists>(
    (ref) => ApiStudentLists(ref.watch(admissionTransportProvider)));
final studentListQueriesProvider =
    Provider<StudentListQueries>((ref) => ref.watch(_api));
final studentListCommandsProvider =
    Provider<StudentListCommands>((ref) => ref.watch(_api));
final accountClaimsProvider = Provider<AccountClaims>(
    (ref) => ApiAccountClaims(ref.watch(apiClientProvider)));
