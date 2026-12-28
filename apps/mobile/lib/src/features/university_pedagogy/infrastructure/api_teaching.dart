import 'package:dio/dio.dart';
import '../../../core/network/api_client.dart';
import '../../identity/application/identity_repository.dart';
import '../../identity/infrastructure/secure_session_store.dart';
import '../application/teaching_ports.dart';
import '../domain/teaching_models.dart';

typedef _Json = Map<String, dynamic>;
_Json _map(Object? value) => Map<String, dynamic>.from(value as Map);
List<_Json> _rows(Object? value) => (value as List).map(_map).toList();
String _id(String value) {
  if (!RegExp(r'^[a-zA-Z0-9_-]{1,128}$').hasMatch(value)) {
    throw const TeachingFailure('forbidden');
  }
  return Uri.encodeComponent(value);
}

class ApiTeaching implements TeachingReadPort, TeachingCommandPort {
  const ApiTeaching(this.api, this.identity);
  final ApiClient api;
  final IdentityRepository identity;

  Future<dynamic> _call(String method, String path, [Object? data]) async {
    final revision = SecureSessionStore.sessionRevision;
    try {
      var session = await identity.currentSession();
      if (session == null) throw const TeachingFailure('forbidden');
      final account = session.accountId;
      if (session.accessExpired) session = await identity.refresh();
      if (session.accountId != account ||
          revision != SecureSessionStore.sessionRevision) {
        throw const TeachingFailure('forbidden');
      }
      final response = await api.dio.request<dynamic>(path,
          data: data,
          options: Options(method: method, headers: {
            'Authorization': 'Bearer ${session.accessToken}',
            'Cache-Control': 'no-store',
            'Pragma': 'no-cache',
          }));
      if ((await identity.currentSession())?.accountId != account ||
          revision != SecureSessionStore.sessionRevision) {
        throw const TeachingFailure('forbidden');
      }
      return response.data;
    } on DioException catch (e) {
      final status = e.response?.statusCode;
      if (status == null || status >= 500) {
        throw const TeachingFailure('network');
      }
      if (status == 403 || status == 401) {
        throw const TeachingFailure('forbidden');
      }
      if (status == 409) throw const TeachingFailure('conflict');
      throw const TeachingFailure('refused');
    }
  }

  String _base(String i, [String module = 'teaching']) =>
      '/v1/$module/institutions/${_id(i)}';
  String _off(String i, String o, [String module = 'teaching']) =>
      '${_base(i, module)}/offerings/${_id(o)}';
  Future<void> _post(String path, Object body) async {
    await _call('POST', path, body);
  }

  TeachingOffering _offering(_Json x) => TeachingOffering(x['id'] as String,
      x['label'] as String, x['state'] as String, x['row_version'] as int);
  TeachingLesson _lesson(_Json x) => TeachingLesson(
      x['id'] as String,
      x['title'] as String,
      DateTime.parse(x['starts_at'] as String),
      DateTime.parse(x['ends_at'] as String),
      x['state'] as String,
      x['summary'] as String,
      x['row_version'] as int);
  TeachingTopic _topic(_Json x) => TeachingTopic(
      x['id'] as String,
      x['title'] as String,
      x['description'] as String,
      x['state'] as String,
      x['planned_minutes'] as int,
      x['row_version'] as int);
  TeachingSyllabus _syllabus(_Json x) {
    final r = _map(x['syllabus']);
    return TeachingSyllabus(
        r['id'] as String,
        r['title'] as String,
        r['overview'] as String,
        r['state'] as String,
        r['row_version'] as int,
        _rows(x['topics']).map(_topic).toList());
  }

  List<TeachingChoice> _choices(Object? x, String label, {String id = 'id'}) =>
      _rows(x)
          .map((r) => TeachingChoice(
              r[id] as String,
              (r[label] as String?)?.trim().isNotEmpty == true
                  ? r[label] as String
                  : 'Nom non renseigné'))
          .toList();

  @override
  Future<List<TeachingOffering>> offerings(String i) async =>
      _rows(await _call('GET', '${_base(i)}/me/offerings'))
          .map(_offering)
          .toList();

  @override
  Future<TeachingCatalog> catalog(String i) async {
    final x = await Future.wait([
      _call('GET', '${_base(i)}/courses'),
      _call('GET', '${_base(i, 'campus')}/cohorts'),
      _call('GET', '${_base(i, 'campus')}/periods'),
    ]);
    return TeachingCatalog(
        _rows(x[0])
            .map((r) => TeachingChoice(
                r['id'] as String, "${r['code']} — ${r['title']}"))
            .toList(),
        _choices(
            _rows(x[1]).where((r) => r['active'] == true).toList(), 'name'),
        _choices(
            _rows(x[2]).where((r) => r['active'] == true).toList(), 'name'));
  }

  @override
  Future<TeachingBoard> board(String i, String o,
      {required bool administrator}) async {
    final values = await Future.wait([
      _call('GET', _off(i, o)),
      _call('GET', '${_off(i, o)}/syllabi'),
      if (administrator) _call('GET', '${_off(i, o)}/eligible-teachers'),
    ]);
    final detail = _map(values[0]);
    _Json binding = {};
    if (administrator) {
      try {
        binding = _map(await _call(
            'GET', '${_off(i, o, 'academic-delivery')}/curriculum'));
      } on TeachingFailure catch (e) {
        // An offering may still need its published curriculum. No fallback on network/auth failures.
        if (e.code != 'refused') rethrow;
      }
    }
    return TeachingBoard(
        _offering(_map(detail['offering'])),
        _rows(detail['sessions']).map(_lesson).toList(),
        _rows(values[1]).map(_syllabus).toList(),
        _rows(detail['teachers'])
            .where((r) => r['active'] == true)
            .map((r) => r['teacher_account_id'] as String)
            .toSet(),
        binding['bound'] == null
            ? null
            : _map(binding['bound'])['curriculum_course_id'] as String,
        _choices(binding['courses'] ?? [], 'title'),
        administrator
            ? _choices(values[2], 'display_name', id: 'account_id')
            : const []);
  }

  @override
  Future<void> createCourse(String i, String code, String title) =>
      _post('${_base(i)}/courses', {'code': code, 'title': title});
  @override
  Future<void> createOffering(String i, String course, String cohort,
          String period, String label) =>
      _post('${_base(i)}/offerings', {
        'course_id': course,
        'cohort_id': cohort,
        'academic_period_id': period,
        'label': label
      });
  @override
  Future<void> bind(String i, String o, String course) => _post(
      '${_off(i, o, 'academic-delivery')}/curriculum',
      {'curriculum_course_id': course});
  @override
  Future<void> assign(String i, String o, String teacher) => _post(
      '${_off(i, o)}/teachers',
      {'teacher_account_id': teacher, 'role': 'lead'});
  @override
  Future<void> publish(String i, TeachingOffering o) =>
      _post('${_off(i, o.id)}/publish', {'expected_version': o.version});
  @override
  Future<void> plan(
          String i, String o, String title, DateTime starts, DateTime ends) =>
      _post('${_off(i, o)}/sessions', {
        'title': title,
        'starts_at': starts.toUtc().toIso8601String(),
        'ends_at': ends.toUtc().toIso8601String()
      });
  @override
  Future<void> complete(String i, TeachingLesson lesson, String summary) =>
      _post('${_base(i)}/sessions/${_id(lesson.id)}/complete',
          {'summary': summary, 'expected_version': lesson.version});
  @override
  Future<void> cancel(String i, TeachingLesson lesson) => _post(
      '${_base(i)}/sessions/${_id(lesson.id)}/cancel',
      {'expected_version': lesson.version});
  @override
  Future<void> createSyllabus(
          String i, String o, String title, String overview) =>
      _post('${_off(i, o)}/syllabi', {'title': title, 'overview': overview});
  @override
  Future<void> addTopic(String i, TeachingSyllabus s, String title,
          String description, int minutes) =>
      _post('${_base(i)}/syllabi/${_id(s.id)}/topics', {
        'title': title,
        'description': description,
        'planned_minutes': minutes
      });
  @override
  Future<void> approve(String i, TeachingSyllabus s) => _post(
      '${_base(i)}/syllabi/${_id(s.id)}/approve',
      {'expected_version': s.version});
  @override
  Future<void> progress(String i, TeachingTopic topic, String state) => _post(
      '${_base(i)}/topics/${_id(topic.id)}/progress',
      {'state': state, 'expected_version': topic.version});
}
