import 'package:dio/dio.dart';

import '../../../core/network/api_client.dart';
import '../../identity/application/identity_repository.dart';
import '../../identity/infrastructure/secure_session_store.dart';
import '../../university_pedagogy/application/teaching_ports.dart';
import '../application/access_ports.dart';
import '../domain/access_settings.dart';
import '../domain/student_holds.dart';

typedef AccessJson = Map<String, dynamic>;
AccessJson _row(Object? raw) => Map<String, dynamic>.from(raw as Map);
List<AccessJson> _rows(Object? raw) => (raw as List).map(_row).toList();
Set<String> _codes(Object? raw) => {...?(raw as List?)?.cast<String>()};
List<AccessChoice> _choices(Object? raw) => _rows(raw)
    .map((c) => (code: c['code'] as String, label: c['label'] as String))
    .toList();

class ApiAccess
    implements
        AccessReadPort,
        AccessCommandPort,
        StudentHoldsReadPort,
        StudentHoldsCommandPort {
  const ApiAccess(this.api, this.identity);
  final ApiClient api;
  final IdentityRepository identity;

  @override
  Future<AccessSettings> settings(String institution) async {
    final x = _row(await _call('GET', '${_access(institution)}/settings'));
    final units = _rows(await _call(
        'GET', '/v1/campus/institutions/${_id(institution)}/units'));
    return AccessSettings(
        permissions: _rows(x['permissions'])
            .map((p) => AccessPermission(p['code'] as String,
                p['module'] as String, p['label'] as String,
                group: p['group'] as String? ?? '',
                sensitive: p['sensitive'] == true,
                writes: p['writes'] == true,
                ownCourses: p['own_courses'] == true,
                needs: _codes(p['needs'])))
            .toList(),
        profiles: _rows(x['profiles'])
            .map((p) => AccessProfile(
                key: p['key'] as String,
                title: p['title'] as String,
                permissions: {...(p['permissions'] as List).cast<String>()},
                version: p['row_version'] as int,
                custom: p['custom'] == true,
                fixed: p['fixed'] == true))
            .toList(),
        models: _rows(x['models'])
            .map((m) =>
                (code: m['code'] as String, label: m['label'] as String))
            .toList(),
        members: _rows(x['members'])
            .map((m) => AccessMember(m['account_id'] as String,
                m['name'] as String, m['role'] as String))
            .toList(),
        assignments: _rows(x['assignments'])
            .map((a) => AccessAssignment(
                a['id'] as String,
                a['account_id'] as String,
                a['profile_key'] as String,
                a['unit'] as String?))
            .toList(),
        units: units
            .where((u) => u['active'] == true)
            .map((u) => (code: u['id'] as String, label: u['name'] as String))
            .toList(),
        watched: _rows(x['watched_pairs'] ?? const [])
            .map((w) => WatchedPair(_codes(w['codes']), w['message'] as String))
            .toList());
  }

  @override
  Future<HoldRules> holdRules(String institution) async {
    final x = _row(await _call('GET', _holds(institution)));
    return HoldRules(
        x['row_version'] as int,
        _rows(x['reasons'])
            .map((r) => HoldReason(r['code'] as String, r['label'] as String,
                _codes(r['blocked'])))
            .toList(),
        _choices(x['processes']));
  }

  @override
  Future<void> saveProfile(String institution, AccessProfile? current,
      String title, Set<String> permissions) async {
    final body = {'title': title, 'permissions': permissions.toList()..sort()};
    final path = '${_access(institution)}/profiles';
    await (current == null
        ? _call('POST', path, body)
        : _call('PUT', '$path/${_id(current.key)}',
            {...body, 'expected_version': current.version}));
  }

  @override
  Future<void> applyModel(String institution, String code) =>
      _call('POST', '${_access(institution)}/models/${_id(code)}');

  @override
  Future<void> assign(
          String institution, String account, String profile, String? unit) =>
      _call('POST', '${_access(institution)}/assignments',
          {'account_id': account, 'profile_key': profile, 'unit_id': unit});

  @override
  Future<void> unassign(String institution, String assignment) =>
      _call('DELETE', '${_access(institution)}/assignments/${_id(assignment)}');

  @override
  Future<void> saveHoldRules(
          String institution, HoldRules current, Map<String, Set<String>> blocked) =>
      _call('PUT', _holds(institution), {
        'blocked': {
          for (final MapEntry(:key, :value) in blocked.entries)
            key: value.toList()..sort()
        },
        'expected_version': current.version
      });

  @override
  Future<StudentHolds> studentHolds(String institution, String student) async {
    final x = _row(await _call('GET', _student(institution, student)));
    return StudentHolds(
        situations: _rows(x['situations'])
            .map((s) => StudentSituation(s['label'] as String,
                _codes(s['stops']).toList(), _codes(s['waived']).toList()))
            .toList(),
        placed: _rows(x['placed'])
            .map((h) => StudentHold(h['id'] as String, h['reason'] as String,
                _codes(h['processes']).toList(),
                active: h['active'] == true,
                expiresOn: h['expires_on'] as String?,
                releaseNote: h['release_note'] as String?))
            .toList(),
        waivers: _rows(x['waivers'])
            .map((w) => StudentWaiver(w['reason'] as String,
                _codes(w['processes']).toList(), w['until'] as String,
                active: w['active'] == true))
            .toList(),
        processes: _choices(x['processes']));
  }

  @override
  Future<void> placeHold(String institution, String student, String reason,
          Set<String> processes, DateTime? expiresOn) =>
      _call('POST', '${_student(institution, student)}/holds', {
        'reason': reason,
        'processes': processes.toList()..sort(),
        'expires_on': expiresOn == null ? null : _day(expiresOn)
      });

  @override
  Future<void> releaseHold(
          String institution, String student, String hold, String note) =>
      _call(
          'POST',
          '${_student(institution, student)}/holds/${_id(hold)}/release',
          {'note': note});

  @override
  Future<void> grantWaiver(String institution, String student, String reason,
          Set<String> processes, DateTime until) =>
      _call('POST', '${_student(institution, student)}/waivers', {
        'reason': reason,
        'processes': processes.toList()..sort(),
        'until': _day(until)
      });

  String _student(String i, String s) =>
      '/v1/student-holds/institutions/${_id(i)}/students/${_id(s)}';
  String _day(DateTime date) => date.toIso8601String().substring(0, 10);
  String _access(String i) => '/v1/access/institutions/${_id(i)}';
  String _holds(String i) => '/v1/student-holds/institutions/${_id(i)}/rules';

  String _id(String id) {
    if (!RegExp(r'^[a-zA-Z0-9_-]{1,128}$').hasMatch(id)) {
      throw const TeachingFailure('forbidden');
    }
    return id;
  }

  Future<dynamic> _call(String method, String path, [AccessJson? body]) async {
    final revision = SecureSessionStore.sessionRevision;
    try {
      var session = await identity.currentSession();
      if (session == null) throw const TeachingFailure('forbidden');
      final account = session.accountId;
      if (session.accessExpired) session = await identity.refresh();
      final response = await api.dio.request<dynamic>(path,
          data: body,
          options: Options(method: method, headers: {
            'Authorization': 'Bearer ${session.accessToken}',
            'Cache-Control': 'no-store',
          }));
      if ((await identity.currentSession())?.accountId != account ||
          revision != SecureSessionStore.sessionRevision) {
        throw const TeachingFailure('forbidden');
      }
      return response.data;
    } on DioException catch (error) {
      final status = error.response?.statusCode;
      throw TeachingFailure(switch (status) {
        401 || 403 => 'forbidden',
        409 => 'conflict',
        null || >= 500 => 'network',
        _ => 'refused',
      });
    }
  }
}
