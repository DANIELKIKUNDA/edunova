import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/di/providers.dart';
import '../application/admission_ports.dart';
import '../application/staff_admission_ports.dart';
import '../infrastructure/api_staff_admissions.dart';
import '../infrastructure/api_candidate_admissions.dart';

final admissionTransportProvider = Provider<AdmissionTransport>((ref) =>
    AdmissionTransport(
        ref.watch(apiClientProvider), ref.watch(identityRepositoryProvider)));
final candidateAdmissionQueriesProvider = Provider<CandidateAdmissionQueries>(
    (ref) => ApiCandidateAdmissions(ref.watch(admissionTransportProvider)));
final candidateAdmissionCommandsProvider = Provider<CandidateAdmissionCommands>(
    (ref) => ApiCandidateAdmissions(ref.watch(admissionTransportProvider)));
final staffAdmissionQueriesProvider = Provider<StaffAdmissionQueries>(
    (ref) => ApiStaffAdmissions(ref.watch(admissionTransportProvider)));
final staffAdmissionCommandsProvider = Provider<StaffAdmissionCommands>(
    (ref) => ApiStaffAdmissions(ref.watch(admissionTransportProvider)));
