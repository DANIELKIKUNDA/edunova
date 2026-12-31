import 'package:dio/dio.dart';

import '../../../core/network/api_client.dart';
import '../../identity/application/identity_repository.dart';
import '../../identity/infrastructure/secure_session_store.dart';
import '../../university_pedagogy/application/teaching_ports.dart';
import '../application/access_ports.dart';
import '../domain/access_settings.dart';

typedef AccessJson = Map<String, dynamic>;
AccessJson _row(Object? raw) => Map<String, dynamic>.from(raw as Map);
List<AccessJson> _rows(Object? raw) => (raw as List).map(_row).toList();

class ApiAccess implements AccessReadPort, AccessCommandPort {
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
                sensitive: p['sensitive'] == true))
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
            .toList());
  }

  @override
  Future<HoldRules> holdRules(String institution) async {
    final x = _row(await _call('GET', _holds(institution)));
    return HoldRules(
        x['row_version'] as int,
        _rows(x['processes'])
            .map((p) => HoldProcess(p['code'] as String, p['label'] as String,
                blocked: p['blocked'] == true))
            .toList());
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
          String institution, HoldRules current, Set<String> blocked) =>
      _call('PUT', _holds(institution), {
        'blocked': blocked.toList()..sort(),
        'expected_version': current.version
      });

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
