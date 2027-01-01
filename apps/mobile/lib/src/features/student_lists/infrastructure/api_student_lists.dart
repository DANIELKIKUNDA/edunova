import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../../../core/network/api_client.dart';
import '../../admissions/infrastructure/api_candidate_admissions.dart';
import '../application/student_list_ports.dart';
import '../domain/student_list.dart';

class ApiStudentLists implements StudentListQueries, StudentListCommands {
  const ApiStudentLists(this.transport);
  final AdmissionTransport transport;

  /// A thousand students take a while to enrol, above all on a slow line.
  static const _patience = Duration(minutes: 4);
  String _of(String i) =>
      '/v1/student-records/institutions/${AdmissionTransport.id(i)}';

  FormData _form(ListFile file, String? cohort, [Json more = const {}]) =>
      FormData.fromMap({
        'file': MultipartFile.fromBytes(file.bytes, filename: file.name),
        if (cohort != null) 'cohort_id': cohort,
        ...more,
      });

  Future<Uint8List> _bytes(String method, String path, [Json? body]) async =>
      Uint8List.fromList(List<int>.from(await transport.call(method, path,
          body: body,
          responseType: ResponseType.bytes,
          patience: _patience) as List));

  @override
  Future<Uint8List> template(String institution) =>
      _bytes('GET', '${_of(institution)}/student-lists/template');

  @override
  Future<CheckedList> check(
      String institution, ListFile file, String? cohort) async {
    final x = jsonMap(await transport.call(
        'POST', '${_of(institution)}/student-lists/check',
        body: _form(file, cohort), patience: _patience));
    return CheckedList(
        agreed: textValue(x, 'agreed'),
        unused: List<String>.from(x['unused'] as List),
        lines: jsonRows(x['lines'])
            .map((l) => ListLine(
                number: l['number'] as int,
                name: '${l['family_name']} ${l['given_names']}'.trim(),
                state: textValue(l, 'state'),
                matricule: optionalText(l, 'matricule'),
                promotion: optionalText(l, 'promotion'),
                problems: List<String>.from(l['problems'] as List)))
            .toList(growable: false));
  }

  @override
  Future<EnrolledList> enrol(String institution, ListFile file, String? cohort,
      String agreed, bool leaveOutWrong) async {
    final x = jsonMap(await transport.call(
        'POST', '${_of(institution)}/student-lists',
        body: _form(file, cohort,
            {'agreed': agreed, 'leave_out_wrong': '$leaveOutWrong'}),
        patience: _patience));
    return EnrolledList(
        x['enrolled'] as int, List<String>.from(x['cohort_ids'] as List));
  }

  @override
  Future<Uint8List> accessSlips(String institution, String cohort) =>
      _bytes('POST', '${_of(institution)}/access-codes', {'cohort_id': cohort});

  @override
  Future<String> accessCode(String institution, String student) async =>
      textValue(
          jsonMap(await transport.call('POST',
              '${_of(institution)}/students/${AdmissionTransport.id(student)}/access-code')),
          'code');
}

/// Nobody is signed in yet: no session is read or sent.
class ApiAccountClaims implements AccountClaims {
  const ApiAccountClaims(this.api);
  final ApiClient api;

  Future<Json> _post(String action, Json body) async {
    try {
      final answer = await api.dio
          .post<dynamic>('/v1/identity/claims/$action', data: body);
      return jsonMap(answer.data);
    } on DioException catch (error) {
      final status = error.response?.statusCode, data = error.response?.data;
      if (status == null || status >= 500) throw const ClaimFailure('network');
      final detail = data is Map ? data['detail'] : null;
      throw ClaimFailure(detail is String ? detail : 'refused');
    }
  }

  @override
  Future<AccountToClaim> preview(String code) async {
    final x = await _post('preview', {'code': code});
    return AccountToClaim(
        textValue(x, 'opened_by'), textValue(x, 'display_name'));
  }

  @override
  Future<void> accept(String code, String login, String password) =>
      _post('accept', {'code': code, 'login': login, 'password': password});
}
