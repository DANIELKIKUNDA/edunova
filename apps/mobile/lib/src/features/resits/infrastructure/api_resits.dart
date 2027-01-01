import '../../admissions/application/admission_ports.dart';
import '../../admissions/infrastructure/api_candidate_admissions.dart';
import '../../university_pedagogy/application/teaching_ports.dart';
import '../application/resit_ports.dart';
import '../domain/resit_models.dart';

double? _number(Object? value) => (value as num?)?.toDouble();
DateTime? _moment(Object? value) =>
    value == null ? null : DateTime.parse(value as String).toLocal();

class ApiResits implements ResitQueries, ResitCommands {
  const ApiResits(this.transport);
  final AdmissionTransport transport;

  /// The boards of this workspace explain a [TeachingFailure].
  Future<dynamic> _call(String method, String path, {Object? body}) async {
    try {
      return await transport.call(method, path, body: body);
    } on AdmissionFailure catch (failure) {
      throw TeachingFailure(failure.kind);
    }
  }

  String _of(String i) => '/v1/resits/institutions/${AdmissionTransport.id(i)}';
  String _course(String i, String c) =>
      '${_of(i)}/courses/${AdmissionTransport.id(c)}';

  ResitCourseView _courseView(Json c, {int students = 0, int filled = 0}) =>
      ResitCourseView(
          id: textValue(c, 'id'),
          title: textValue(c, 'title'),
          version: c['row_version'] as int,
          published: c['published_at'] != null,
          students: students,
          filled: filled,
          starts: _moment(c['starts_at']),
          room: optionalText(c, 'room'));

  ResitSessionView _session(Json s,
          {String cohort = '', List<ResitCourseView> courses = const []}) =>
      ResitSessionView(
          name: textValue(s, 'name'),
          cohort: cohort,
          kept: textValue(s, 'kept_mark'),
          passMark: _number(s['pass_mark'])!,
          courses: courses);

  @override
  Future<ResitHome> home(String institution, {required bool student}) async {
    if (!student) {
      final rows = jsonRows(
          await _call('GET', '${_of(institution)}/sessions'));
      return ResitHome(
          sessions: rows
              .map((x) => _session(jsonMap(x['session']),
                  cohort: x['cohort'] as String,
                  courses: jsonRows(x['courses'])
                      .map((c) => _courseView(jsonMap(c['course']),
                          students: c['students'] as int,
                          filled: c['filled'] as int))
                      .toList(growable: false)))
              .toList(growable: false));
    }
    final x =
        jsonMap(await _call('GET', '${_of(institution)}/mine'));
    return ResitHome(
        mine: jsonRows(x['resits'])
            .map((m) => MyResit(
                title: textValue(m, 'title'),
                session: textValue(m, 'session'),
                first: _number(m['first_mark'])!,
                published: m['published'] == true,
                starts: _moment(m['starts_at']),
                room: optionalText(m, 'room'),
                obtained: _number(m['obtained']),
                absent: m['absent'] == true,
                retained: _number(m['retained']),
                passed: m['passed'] as bool?))
            .toList(growable: false),
        owed: jsonRows(x['owed'])
            .map((o) => OwedCourses(
                textValue(o, 'session'),
                o['decision'] == 'carry',
                (o['courses'] as List)
                    .cast<List>()
                    .map((c) => OwedCourse(
                        c[0] as String, _number(c[1])!, _number(c[2])!))
                    .toList(growable: false)))
            .toList(growable: false));
  }

  @override
  Future<ResitSheet> sheet(String institution, String course) async {
    final x = jsonMap(await _call('GET', _course(institution, course)));
    final may = jsonMap(x['may']);
    return ResitSheet(
        session: _session(jsonMap(x['session'])),
        course: _courseView(jsonMap(x['course'])),
        mayEnter: may['enter'] == true,
        mayPlan: may['plan'] == true,
        mayPublish: may['publish'] == true,
        lines: jsonRows(x['lines']).map((l) {
          final e = jsonMap(l['entry']);
          return ResitLine(
              id: textValue(e, 'id'),
              version: e['row_version'] as int,
              name: l['name'] as String,
              matricule: l['matricule'] as String,
              first: _number(e['first_mark'])!,
              obtained: _number(e['obtained']),
              absent: e['absent'] == true,
              retained: _number(l['retained']),
              passed: l['passed'] as bool?);
        }).toList(growable: false));
  }

  @override
  Future<void> open(
          String institution, String jury, String name, String kept) =>
      _call('POST', '${_of(institution)}/sessions',
          body: {'jury_session_id': jury, 'name': name, 'kept_mark': kept});

  @override
  Future<void> plan(String institution, ResitCourseView course,
          DateTime starts, String room) =>
      _call('POST', '${_course(institution, course.id)}/plan', body: {
        'expected_version': course.version,
        'starts_at': starts.toUtc().toIso8601String(),
        'room': room
      });

  @override
  Future<void> mark(String institution, String course, ResitLine line,
          double? obtained) =>
      _call('PUT',
          '${_course(institution, course)}/entries/${AdmissionTransport.id(line.id)}',
          body: {
            'expected_version': line.version,
            'obtained': obtained,
            'absent': obtained == null
          });

  @override
  Future<void> publish(String institution, ResitCourseView course) =>
      _call('POST', '${_course(institution, course.id)}/publish',
          body: {'expected_version': course.version});
}
