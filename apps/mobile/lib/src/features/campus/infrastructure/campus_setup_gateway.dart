import 'package:dio/dio.dart';

import '../../../core/network/api_client.dart';
import '../../identity/application/identity_repository.dart';

import '../application/campus_setup_projection.dart';
export '../application/campus_setup_projection.dart';

/// Online-only academic configuration. No institutional data is cached here.
/// Membership and write permissions remain authoritative on the server.
class CampusSetupGateway {
  CampusSetupGateway({
    required ApiClient api,
    required IdentityRepository identity,
  }) : _api = api,
       _identity = identity;
  final ApiClient _api;
  final IdentityRepository _identity;

  static String id(String value) {
    if (!RegExp(r'^[a-zA-Z0-9_-]{1,128}$').hasMatch(value)) {
      throw ArgumentError('Identifiant institutionnel invalide');
    }
    return Uri.encodeComponent(value);
  }

  Future<dynamic> _request(
    String method,
    String path, {
    CampusRow? body,
    CampusRow? query,
  }) async {
    var session = await _identity.currentSession();
    if (session == null) throw StateError('authentication_required');
    if (session.accessExpired) session = await _identity.refresh();
    final response = await _api.dio.request<dynamic>(
      path,
      data: body,
      queryParameters: query,
      options: Options(
        method: method,
        headers: {
          'Authorization': 'Bearer ${session.accessToken}',
          'Cache-Control': 'no-store',
          'Pragma': 'no-cache',
        },
      ),
    );
    return response.data;
  }

  Future<List<CampusRow>> _list(String path) async =>
      (await _request('GET', path) as List)
          .map((row) => CampusRow.from(row as Map))
          .toList();

  Future<CampusRow> _post(
    String path,
    CampusRow body, {
    CampusRow? query,
  }) async => CampusRow.from(
    await _request('POST', path, body: body, query: query) as Map,
  );

  Future<CampusRow> _patch(String path, CampusRow body) async =>
      CampusRow.from(await _request('PATCH', path, body: body) as Map);

  String _campus(String iid) => '/v1/campus/institutions/${id(iid)}';
  String _academic(String iid) =>
      '/v1/academic/institutions/${id(iid)}/curricula';

  Future<List<CampusRow>> memberships() => _list('/v1/campus/me/institutions');
  Future<CampusRow> createInstitution(CampusRow data) =>
      _post('/v1/campus/institutions', data);
  Future<CampusRow> updateInstitution(String iid, CampusRow data) =>
      _patch(_campus(iid), data);
  Future<List<CampusRow>> members(String iid) =>
      _list('${_campus(iid)}/members');
  Future<CampusRow> inviteMember(String iid, CampusRow data) =>
      _post('${_campus(iid)}/members/invitations', data);
  Future<CampusRow> changeMemberRole(
    String iid,
    String accountId,
    CampusRow data,
  ) => _patch('${_campus(iid)}/members/${id(accountId)}/role', data);
  Future<CampusRow> changeMemberState(
    String iid,
    String accountId,
    CampusRow data,
  ) => _patch('${_campus(iid)}/members/${id(accountId)}/state', data);
  Future<CampusRow> renameUnit(String iid, String uid, CampusRow data) =>
      _patch('${_campus(iid)}/units/${id(uid)}', data);
  Future<CampusRow> renamePeriod(String iid, String pid, CampusRow data) =>
      _patch('${_campus(iid)}/periods/${id(pid)}', data);
  Future<CampusRow> renameCohort(String iid, String cid, CampusRow data) =>
      _patch('${_campus(iid)}/cohorts/${id(cid)}', data);
  Future<List<CampusRow>> units(String iid) => _list('${_campus(iid)}/units');
  Future<List<CampusRow>> periods(String iid) =>
      _list('${_campus(iid)}/periods');
  Future<List<CampusRow>> cohorts(String iid) =>
      _list('${_campus(iid)}/cohorts');
  Future<List<CampusRow>> curricula(String iid) => _list(_academic(iid));
  Future<CampusRow> curriculum(String iid, String cid) async => CampusRow.from(
    await _request('GET', '${_academic(iid)}/${id(cid)}') as Map,
  );
  Future<CampusRow> createUnit(String iid, CampusRow data) =>
      _post('${_campus(iid)}/units', data);
  Future<CampusRow> createPeriod(String iid, CampusRow data) =>
      _post('${_campus(iid)}/periods', data);
  Future<CampusRow> createCohort(String iid, CampusRow data) =>
      _post('${_campus(iid)}/cohorts', data);
  Future<CampusRow> createCurriculum(String iid, CampusRow data) =>
      _post(_academic(iid), data);
  Future<CampusRow> createSubject(String iid, String cid, CampusRow data) =>
      _post('${_academic(iid)}/${id(cid)}/courses', data);
  Future<CampusRow> reviseSubject(
    String iid,
    String cid,
    String courseId,
    CampusRow data,
  ) => _patch('${_academic(iid)}/${id(cid)}/courses/${id(courseId)}', data);
  Future<CampusRow> removeSubject(
    String iid,
    String cid,
    String courseId,
    int version,
  ) async => CampusRow.from(
    await _request(
      'DELETE',
      '${_academic(iid)}/${id(cid)}/courses/${id(courseId)}',
      query: {'expected_version': version},
    ) as Map,
  );
  Future<CampusRow> removePrerequisite(
    String iid,
    String cid,
    String courseId,
    String requiredId,
    int version,
  ) async => CampusRow.from(
    await _request(
      'DELETE',
      '${_academic(iid)}/${id(cid)}/prerequisites/${id(courseId)}/${id(requiredId)}',
      query: {'expected_version': version},
    ) as Map,
  );
  Future<CampusRow> validateCurriculum(String iid, String cid) async =>
      CampusRow.from(
        await _request('GET', '${_academic(iid)}/${id(cid)}/validate') as Map,
      );
  Future<CampusRow> publishCurriculum(String iid, String cid, int version) =>
      _post(
        '${_academic(iid)}/${id(cid)}/publish',
        {},
        query: {'expected_version': version},
      );
  Future<CampusRow> cloneCurriculum(String iid, String cid, CampusRow data) =>
      _post('${_academic(iid)}/${id(cid)}/clone', data);
  Future<CampusRow> retireCurriculum(String iid, String cid, int version) =>
      _post(
        '${_academic(iid)}/${id(cid)}/retire',
        {},
        query: {'expected_version': version},
      );
  Future<CampusRow> addPrerequisite(String iid, String cid, CampusRow data) =>
      _post('${_academic(iid)}/${id(cid)}/prerequisites', data);
  Future<CampusRow> bindCohort(String iid, String cid, String cohortId) =>
      _post('${_academic(iid)}/${id(cid)}/cohorts/${id(cohortId)}', {});
}
