import '../../admissions/infrastructure/api_candidate_admissions.dart';
import '../application/next_cycle_ports.dart';
import '../domain/next_cycle.dart';

class ApiNextCycle implements NextCycleQueries, NextCycleCommands {
  const ApiNextCycle(this.transport);
  final AdmissionTransport transport;
  static const _patience = Duration(minutes: 4);
  String _of(String i) =>
      '/v1/student-records/institutions/${AdmissionTransport.id(i)}/next-cycle';

  @override
  Future<NextCycleBoard> board(String institution) async {
    final x = jsonMap(
        await transport.call('GET', _of(institution), patience: _patience));
    return NextCycleBoard(
        jsonRows(x['entrances'])
            .map((e) => Entrance(
                id: textValue(e, 'id'),
                name: textValue(e, 'name'),
                year: textValue(e, 'year'),
                programme: textValue(e, 'programme')))
            .toList(growable: false),
        jsonRows(x['graduates'])
            .map((g) => Graduate(
                id: textValue(g, 'id'),
                name: textValue(g, 'name'),
                matricule: textValue(g, 'matricule'),
                title: textValue(g, 'title'),
                on: textValue(g, 'conferred_on'),
                honour: optionalText(g, 'honour')))
            .toList(growable: false));
  }

  @override
  Future<EnteredCycle> enter(
      String institution, String entrance, List<String> students) async {
    final x = jsonMap(await transport.call('POST', _of(institution),
        body: {'cohort_id': entrance, 'student_ids': students},
        patience: _patience));
    return EnteredCycle(x['entered'] as int, List<String>.from(x['held'] as List));
  }
}
