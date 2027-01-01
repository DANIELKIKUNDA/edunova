import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../../admissions/infrastructure/api_candidate_admissions.dart';
import '../application/graduation_ports.dart';
import '../domain/graduation.dart';

class ApiGraduation implements GraduationQueries, GraduationCommands {
  const ApiGraduation(this.transport);
  final AdmissionTransport transport;

  /// Every year of every student is read again: a slow line needs time.
  static const _patience = Duration(minutes: 4);
  String _of(String i) =>
      '/v1/graduation/institutions/${AdmissionTransport.id(i)}';
  String _documents(String i) =>
      '/v1/official-documents/institutions/${AdmissionTransport.id(i)}';

  Json _terms(DegreeTerms t) => {
        'cohort_id': t.cohort,
        'grade': t.grade.name,
        'title': t.title,
        'required_credits': t.credits,
        'honour_basis': t.wholeProgramme ? 'programme' : 'final_year',
        'conferred_on': t.on.toIso8601String().split('T').first,
      };

  static double _number(Object? value) => (value as num).toDouble();

  static List<Degree> _degrees(Object? raw) => jsonRows(raw)
      .map((d) => Degree(
          id: textValue(d, 'id'),
          number: textValue(d, 'register_number'),
          name: textValue(d, 'name'),
          matricule: textValue(d, 'matricule'),
          title: textValue(d, 'title'),
          on: textValue(d, 'conferred_on'),
          honour: optionalText(d, 'honour'),
          diploma: optionalText(d, 'diploma_id'),
          stands: d['state'] == 'conferred',
          reason: optionalText(d, 'withdrawal_reason')))
      .toList(growable: false);

  @override
  Future<GraduationBoard> board(String institution) async {
    final x = jsonMap(
        await transport.call('GET', '${_of(institution)}/cohorts'));
    final usual = jsonMap(x['usual_credits']);
    return GraduationBoard(
        jsonRows(x['cohorts'])
            .map((c) => EndingCohort(
                id: textValue(c, 'id'),
                name: textValue(c, 'name'),
                year: textValue(c, 'year'),
                programme: textValue(c, 'programme'),
                lastTitle: optionalText(c, 'last_title')))
            .toList(growable: false),
        {for (final g in DegreeGrade.values) g: _number(usual[g.name])},
        _degrees(await transport.call('GET', '${_of(institution)}/awards')));
  }

  @override
  Future<CheckedGraduates> check(String institution, DegreeTerms terms) async {
    final x = jsonMap(await transport.call(
        'POST', '${_of(institution)}/check',
        body: _terms(terms), patience: _patience));
    return CheckedGraduates(
        textValue(x, 'agreed'),
        jsonRows(x['lines'])
            .map((l) => GraduateLine(
                id: textValue(l, 'student_id'),
                name: textValue(l, 'name'),
                matricule: textValue(l, 'matricule'),
                credits: _number(l['credits']),
                recognised: _number(l['recognised']),
                missing: List<String>.from(l['missing'] as List),
                average: (l['average'] as num?)?.toDouble(),
                honour: optionalText(l, 'honour'),
                problem: optionalText(l, 'problem')))
            .toList(growable: false));
  }

  @override
  Future<List<Degree>> mine(String institution) async =>
      _degrees(await transport.call('GET', '${_of(institution)}/mine'));

  Future<Uint8List> _bytes(String method, String path, [Json? body]) async =>
      Uint8List.fromList(List<int>.from(await transport.call(method, path,
          body: body,
          responseType: ResponseType.bytes,
          patience: _patience) as List));

  @override
  Future<Uint8List> diploma(String institution, String document) => _bytes(
      'GET',
      '${_documents(institution)}/documents/${AdmissionTransport.id(document)}/pdf');

  @override
  Future<Uint8List> diplomas(String institution, List<String> degrees) =>
      _bytes('POST', '${_documents(institution)}/diplomas/print',
          {'award_ids': degrees});

  @override
  Future<int> confer(
      String institution, DegreeTerms terms, String agreed) async {
    final x = jsonMap(await transport.call(
        'POST', '${_of(institution)}/awards',
        body: {..._terms(terms), 'agreed': agreed}, patience: _patience));
    return x['conferred'] as int;
  }

  @override
  Future<void> recognise(String institution, String cohort,
          List<String> students, double credits, String reason) =>
      transport.call('POST', '${_of(institution)}/credits', body: {
        'cohort_id': cohort,
        'student_ids': students,
        'credits': credits,
        'reason': reason,
      });

  @override
  Future<(int, int)> prepareDiplomas(
      String institution, List<String> degrees) async {
    final x = jsonMap(await transport.call(
        'POST', '${_documents(institution)}/diplomas',
        body: {'award_ids': degrees}, patience: _patience));
    return (x['prepared'] as int, (x['held'] as List).length);
  }

  @override
  Future<void> withdraw(String institution, String degree, String reason) =>
      transport.call('POST',
          '${_of(institution)}/awards/${AdmissionTransport.id(degree)}/withdraw',
          body: {'reason': reason});
}
