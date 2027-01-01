import '../../admissions/infrastructure/api_candidate_admissions.dart';
import '../application/year_move_ports.dart';
import '../domain/year_move.dart';

class ApiYearMoves implements YearMoveQueries, YearMoveCommands {
  const ApiYearMoves(this.transport);
  final AdmissionTransport transport;

  /// Hundreds of files and course lists take a while, above all on a slow line.
  static const _patience = Duration(minutes: 4);
  String _of(String i) =>
      '/v1/student-records/institutions/${AdmissionTransport.id(i)}/year-moves';
  Json _body(String origin, String? upper, String? same) =>
      {'origin_id': origin, 'upper_id': upper, 'same_id': same};

  @override
  Future<List<YearCohort>> cohorts(String institution) async =>
      jsonRows(await transport.call('GET', '${_of(institution)}/cohorts'))
          .map((c) => YearCohort(
              id: textValue(c, 'id'),
              name: textValue(c, 'name'),
              level: textValue(c, 'level'),
              programme: textValue(c, 'program_unit_id'),
              year: textValue(c, 'year'),
              starts: DateTime.parse(textValue(c, 'starts_on')),
              hasCourses: c['has_programme'] == true))
          .toList(growable: false);

  @override
  Future<CheckedMoves> check(
      String institution, String origin, String? upper, String? same) async {
    final x = jsonMap(await transport.call('POST', '${_of(institution)}/check',
        body: _body(origin, upper, same), patience: _patience));
    return CheckedMoves(
        textValue(x, 'agreed'),
        jsonRows(x['lines'])
            .map((l) => YearMoveLine(
                name: textValue(l, 'name'),
                matricule: textValue(l, 'matricule'),
                move: optionalText(l, 'move'),
                destination: optionalText(l, 'destination'),
                problem: optionalText(l, 'problem')))
            .toList(growable: false));
  }

  @override
  Future<int> apply(String institution, String origin, String? upper,
      String? same, String agreed) async {
    final x = jsonMap(await transport.call('POST', _of(institution),
        body: {..._body(origin, upper, same), 'agreed': agreed},
        patience: _patience));
    return x['moved'] as int;
  }
}
