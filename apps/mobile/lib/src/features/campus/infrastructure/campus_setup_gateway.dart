import 'package:dio/dio.dart';

import '../../../core/network/api_client.dart';
import '../../identity/application/identity_repository.dart';

typedef CampusRow = Map<String, dynamic>;

/// Online-only academic configuration. No institutional data is cached here.
/// Membership and write permissions remain authoritative on the server.
class CampusSetupGateway {
  CampusSetupGateway({required ApiClient api, required IdentityRepository identity})
      : _api = api, _identity = identity;
  final ApiClient _api;
  final IdentityRepository _identity;

  static String id(String value) {
    if (!RegExp(r'^[a-zA-Z0-9_-]{1,128}$').hasMatch(value)) {
      throw ArgumentError('Identifiant institutionnel invalide');
    }
    return Uri.encodeComponent(value);
  }

  Future<dynamic> _request(String method, String path, {CampusRow? body,
      CampusRow? query}) async {
    var session = await _identity.currentSession();
    if (session == null) throw StateError('authentication_required');
    if (session.accessExpired) session = await _identity.refresh();
    final response = await _api.dio.request<dynamic>(path, data: body,
      queryParameters: query, options: Options(method: method, headers: {
        'Authorization': 'Bearer ${session.accessToken}',
        'Cache-Control': 'no-store', 'Pragma': 'no-cache',
      }));
    return response.data;
  }

  Future<List<CampusRow>> _list(String path) async =>
      (await _request('GET', path) as List)
          .map((row) => CampusRow.from(row as Map)).toList();

  Future<CampusRow> _post(String path, CampusRow body, {CampusRow? query}) async =>
      CampusRow.from(await _request('POST', path, body: body, query: query) as Map);

  String _campus(String iid) => '/v1/campus/institutions/${id(iid)}';
  String _academic(String iid) => '/v1/academic/institutions/${id(iid)}/curricula';

  Future<List<CampusRow>> memberships() => _list('/v1/campus/me/institutions');
  Future<CampusRow> createInstitution(CampusRow data) => _post('/v1/campus/institutions', data);
  Future<List<CampusRow>> units(String iid) => _list('${_campus(iid)}/units');
  Future<List<CampusRow>> periods(String iid) => _list('${_campus(iid)}/periods');
  Future<List<CampusRow>> cohorts(String iid) => _list('${_campus(iid)}/cohorts');
  Future<List<CampusRow>> curricula(String iid) => _list(_academic(iid));
  Future<CampusRow> curriculum(String iid, String cid) async =>
      CampusRow.from(await _request('GET', '${_academic(iid)}/${id(cid)}') as Map);
  Future<CampusRow> createUnit(String iid, CampusRow data) => _post('${_campus(iid)}/units', data);
  Future<CampusRow> createPeriod(String iid, CampusRow data) => _post('${_campus(iid)}/periods', data);
  Future<CampusRow> createCohort(String iid, CampusRow data) => _post('${_campus(iid)}/cohorts', data);
  Future<CampusRow> createCurriculum(String iid, CampusRow data) => _post(_academic(iid), data);
  Future<CampusRow> createSubject(String iid, String cid, CampusRow data) =>
      _post('${_academic(iid)}/${id(cid)}/courses', data);
  Future<CampusRow> validateCurriculum(String iid, String cid) async =>
      CampusRow.from(await _request('GET', '${_academic(iid)}/${id(cid)}/validate') as Map);
  Future<CampusRow> publishCurriculum(String iid, String cid, int version) =>
      _post('${_academic(iid)}/${id(cid)}/publish', {}, query: {'expected_version': version});
  Future<CampusRow> bindCohort(String iid, String cid, String cohortId) =>
      _post('${_academic(iid)}/${id(cid)}/cohorts/${id(cohortId)}', {});
}

/// Faculty administrators may only manage descendants of their assigned unit.
List<CampusRow> campusSetupScopedUnits(List<CampusRow> units, CampusRow membership) {
  if (membership['role'] != 'faculty_admin') {
    return units.where((unit) => unit['active'] == true).toList();
  }
  final root = membership['unit_id'];
  if (root is! String || !units.any((u) => u['id'] == root && u['active'] == true)) {
    return const [];
  }
  final allowed = <String>{root};
  var changed = true;
  while (changed) {
    changed = false;
    for (final unit in units) {
      if (unit['active'] == true && allowed.contains(unit['parent_id']) && unit['id'] is String) {
        changed = allowed.add(unit['id'] as String) || changed;
      }
    }
  }
  return units.where((u) => allowed.contains(u['id']) && u['active'] == true).toList();
}

const campusStructureRoles = {'owner', 'rector', 'admin', 'academic_admin', 'faculty_admin'};
const campusCurriculumRoles = {'owner', 'rector', 'admin', 'academic_admin'};

/// Mirrors the server's effective-year rule. A cohort may belong to an
/// academic year itself or one of its semesters/terms, including later years.
List<CampusRow> campusSetupCompatibleCohorts(CampusRow curriculum,
    List<CampusRow> cohorts, List<CampusRow> periods) {
  final byId = {for (final p in periods) p['id']: p};
  final effective = byId[curriculum['effective_academic_year_id']];
  if (effective == null || effective['kind'] != 'academic_year') return [];
  final start = DateTime.tryParse((effective['starts_on'] ?? '').toString());
  if (start == null) return [];
  bool eligible(CampusRow cohort) {
    if (cohort['active'] != true ||
        cohort['program_unit_id'] != curriculum['program_unit_id']) return false;
    final seen = <Object?>{};
    Object? periodId = cohort['academic_period_id'];
    while (periodId != null && seen.add(periodId)) {
      final period = byId[periodId];
      if (period == null || period['active'] != true) return false;
      if (period['kind'] == 'academic_year') {
        final date = DateTime.tryParse((period['starts_on'] ?? '').toString());
        return date != null && !date.isBefore(start);
      }
      periodId = period['parent_id'];
    }
    return false;
  }
  return cohorts.where(eligible).toList();
}
