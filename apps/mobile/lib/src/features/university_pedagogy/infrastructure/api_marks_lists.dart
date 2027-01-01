import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../../admissions/infrastructure/api_candidate_admissions.dart';
import '../application/marks_list_ports.dart';
import '../domain/marks_list.dart';

class ApiMarksLists implements MarksListQueries, MarksListCommands {
  const ApiMarksLists(this.transport);
  final AdmissionTransport transport;
  static const _patience = Duration(minutes: 4);

  String _of(String institution, String book) =>
      '/v1/gradebook/institutions/${AdmissionTransport.id(institution)}/gradebooks/${AdmissionTransport.id(book)}/marks-lists';

  FormData _form(ListFile file, String? component, [Json more = const {}]) =>
      FormData.fromMap({
        'file': MultipartFile.fromBytes(file.bytes, filename: file.name),
        if (component != null) 'component_id': component,
        ...more,
      });

  @override
  Future<Uint8List> sheet(String institution, String book) async =>
      Uint8List.fromList(List<int>.from(await transport.call(
          'GET', '${_of(institution, book)}/sheet',
          responseType: ResponseType.bytes, patience: _patience) as List));

  @override
  Future<CheckedMarks> check(
      String institution, String book, ListFile file, String? component) async {
    final x = jsonMap(await transport.call(
        'POST', '${_of(institution, book)}/check',
        body: _form(file, component), patience: _patience));
    return CheckedMarks(
        agreed: textValue(x, 'agreed'),
        components: List<String>.from(x['components'] as List),
        unused: List<String>.from(x['unused'] as List),
        withoutMark: List<String>.from(x['without_mark'] as List),
        entries: jsonRows(x['entries'])
            .map((e) => MarkEntry(
                number: e['number'] as int,
                name: textValue(e, 'name'),
                state: textValue(e, 'state'),
                component: optionalText(e, 'component'),
                mark: optionalText(e, 'mark'),
                before: optionalText(e, 'before'),
                problem: optionalText(e, 'problem'),
                lowered: e['lowered'] == true))
            .toList(growable: false));
  }

  @override
  Future<int> record(String institution, String book, ListFile file,
      String? component, String agreed, bool leaveOutWrong) async {
    final x = jsonMap(await transport.call('POST', _of(institution, book),
        body: _form(file, component,
            {'agreed': agreed, 'leave_out_wrong': '$leaveOutWrong'}),
        patience: _patience));
    return x['recorded'] as int;
  }
}
