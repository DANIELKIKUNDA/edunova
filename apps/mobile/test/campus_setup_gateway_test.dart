import 'package:dio/dio.dart';
import 'package:edunova/src/core/network/api_client.dart';
import 'package:edunova/src/features/campus/infrastructure/campus_setup_gateway.dart';
import 'package:edunova/src/features/identity/application/identity_repository.dart';
import 'package:edunova/src/features/identity/domain/auth_session.dart';
import 'package:flutter_test/flutter_test.dart';

class _Identity implements IdentityRepository {
  _Identity(this.session);
  final AuthSession? session;
  @override Future<AuthSession?> currentSession() async => session;
  @override dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  test('all write paths match the Campus and academic contracts', () async {
    final requests = <RequestOptions>[];
    final dio = Dio(BaseOptions(baseUrl: 'https://edunova.example'));
    addTearDown(dio.close);
    dio.interceptors.add(InterceptorsWrapper(onRequest: (options, handler) {
      requests.add(options);
      handler.resolve(Response<dynamic>(requestOptions: options, statusCode: 200,
        data: options.method == 'GET' && options.path.endsWith('/curricula')
          ? <dynamic>[] : <String, dynamic>{'id': 'created'}));
    }));
    final gateway = CampusSetupGateway(api: ApiClient(dio: dio), identity: _Identity(
      AuthSession(accountId: 'owner', displayName: 'Responsable', accessToken: 'test',
        refreshToken: 'refresh', expiresAt: DateTime.utc(2030))));
    await gateway.createInstitution({'name': 'Université', 'slug': 'uni'});
    await gateway.createUnit('i', {'kind': 'program', 'parent_id': 'f'});
    await gateway.createPeriod('i', {'kind': 'academic_year'});
    await gateway.createCohort('i', {'program_unit_id': 'p', 'academic_period_id': 'y'});
    await gateway.createCurriculum('i', {'program_unit_id': 'p', 'effective_academic_year_id': 'y'});
    await gateway.createSubject('i', 'c', {'code': 'M1', 'semester': 1});
    await gateway.validateCurriculum('i', 'c');
    await gateway.publishCurriculum('i', 'c', 3);
    await gateway.bindCohort('i', 'c', 'cohort');
    await gateway.curricula('i');
    expect(requests.map((r) => r.path), [
      '/v1/campus/institutions', '/v1/campus/institutions/i/units',
      '/v1/campus/institutions/i/periods', '/v1/campus/institutions/i/cohorts',
      '/v1/academic/institutions/i/curricula', '/v1/academic/institutions/i/curricula/c/courses',
      '/v1/academic/institutions/i/curricula/c/validate', '/v1/academic/institutions/i/curricula/c/publish',
      '/v1/academic/institutions/i/curricula/c/cohorts/cohort', '/v1/academic/institutions/i/curricula']);
    expect(requests[7].queryParameters['expected_version'], 3);
    expect(requests.every((r) => r.headers['Authorization'] == 'Bearer test'), isTrue);
    expect(requests.every((r) => r.headers['Cache-Control'] == 'no-store'), isTrue);
    expect(() => gateway.createUnit('i/../foreign', {}), throwsArgumentError);
  });

  test('anonymous requests never reach the transport', () async {
    final dio = Dio(BaseOptions(baseUrl: 'https://edunova.example'));
    addTearDown(dio.close);
    dio.interceptors.add(InterceptorsWrapper(onRequest: (_, __) => fail('Anonymous request')));
    final gateway = CampusSetupGateway(api: ApiClient(dio: dio), identity: _Identity(null));
    await expectLater(gateway.createInstitution({'name': 'Université'}), throwsStateError);
  });

  test('faculty scope includes only its active descendants and fails closed', () {
    final units = <CampusRow>[
      {'id': 'own', 'kind': 'faculty', 'active': true},
      {'id': 'program', 'parent_id': 'department', 'active': true},
      {'id': 'department', 'parent_id': 'own', 'active': true},
      {'id': 'other', 'kind': 'faculty', 'active': true},
      {'id': 'foreign', 'parent_id': 'other', 'active': true},
      {'id': 'inactive', 'parent_id': 'own', 'active': false},
      {'id': 'hidden', 'parent_id': 'inactive', 'active': true},
    ];
    expect(campusSetupScopedUnits(units, {'role': 'faculty_admin', 'unit_id': 'own'})
      .map((r) => r['id']), unorderedEquals(['own', 'program', 'department']));
    expect(campusSetupScopedUnits(units, {'role': 'faculty_admin'}), isEmpty);
  });
  test('published curriculum follows its initial or later year, including semesters', () {
    final periods = <CampusRow>[
      {'id': 'old', 'kind': 'academic_year', 'active': true, 'starts_on': '2025-09-01'},
      {'id': 'first', 'kind': 'academic_year', 'active': true, 'starts_on': '2026-09-01'},
      {'id': 'later', 'kind': 'academic_year', 'active': true, 'starts_on': '2027-09-01'},
      {'id': 'semester', 'kind': 'semester', 'active': true, 'parent_id': 'later'},
      {'id': 'cycle', 'kind': 'term', 'active': true, 'parent_id': 'cycle'},
    ];
    CampusRow cohort(String id, String period, {String program = 'p', bool active = true}) =>
        {'id': id, 'program_unit_id': program, 'academic_period_id': period, 'active': active};
    final cohorts = [cohort('old', 'old'), cohort('first', 'first'),
      cohort('later', 'semester'), cohort('cycle', 'cycle'),
      cohort('foreign', 'later', program: 'other'), cohort('inactive', 'first', active: false)];
    expect(campusSetupCompatibleCohorts(
      {'program_unit_id': 'p', 'effective_academic_year_id': 'first'}, cohorts, periods)
      .map((c) => c['id']), ['first', 'later']);
  });
}
