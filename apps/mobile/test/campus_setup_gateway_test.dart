import 'package:dio/dio.dart';
import 'package:edunova/src/core/network/api_client.dart';
import 'package:edunova/src/features/campus/infrastructure/campus_setup_gateway.dart';
import 'package:edunova/src/features/identity/application/identity_repository.dart';
import 'package:edunova/src/features/identity/domain/auth_session.dart';
import 'package:flutter_test/flutter_test.dart';

class _Identity implements IdentityRepository {
  _Identity(this.session);
  final AuthSession? session;
  @override
  Future<AuthSession?> currentSession() async => session;
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  test(
      'academic hierarchy renders parent before children, scoped and malformed safe',
      () {
    final rows = [
      {'id': 'programme', 'name': 'Programme', 'parent_id': 'departement'},
      {'id': 'departement', 'name': 'Département', 'parent_id': 'faculte'},
      {'id': 'faculte', 'name': 'Faculté', 'parent_id': 'campus-withheld'},
      {'id': 'other', 'name': 'Autre', 'parent_id': null},
      {'id': 'a', 'name': 'Cycle A', 'parent_id': 'b'},
      {'id': 'b', 'name': 'Cycle B', 'parent_id': 'a'},
    ];
    final ordered = campusSetupHierarchy(rows);
    expect(ordered.map((entry) => entry.row['id']).toList(),
        ['other', 'faculte', 'departement', 'programme', 'a', 'b']);
    expect(ordered.map((entry) => entry.depth).toList(), [0, 0, 1, 2, 0, 1]);
  });

  test('all write paths match the Campus and academic contracts', () async {
    final requests = <RequestOptions>[];
    final dio = Dio(BaseOptions(baseUrl: 'https://edunova.example'));
    addTearDown(dio.close);
    dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) {
          requests.add(options);
          handler.resolve(
            Response<dynamic>(
              requestOptions: options,
              statusCode: 200,
              data:
                  options.method == 'GET' && options.path.endsWith('/curricula')
                      ? <dynamic>[]
                      : <String, dynamic>{'id': 'created'},
            ),
          );
        },
      ),
    );
    final gateway = CampusSetupGateway(
      api: ApiClient(dio: dio),
      identity: _Identity(
        AuthSession(
          accountId: 'owner',
          displayName: 'Responsable',
          accessToken: 'test',
          refreshToken: 'refresh',
          expiresAt: DateTime.utc(2030),
        ),
      ),
    );
    await gateway.createInstitution({'name': 'Université', 'slug': 'uni'});
    await gateway.createUnit('i', {'kind': 'program', 'parent_id': 'f'});
    await gateway.createPeriod('i', {'kind': 'academic_year'});
    await gateway.createCohort('i', {
      'program_unit_id': 'p',
      'academic_period_id': 'y',
    });
    await gateway.createCurriculum('i', {
      'program_unit_id': 'p',
      'effective_academic_year_id': 'y',
    });
    await gateway.createSubject('i', 'c', {'code': 'M1', 'semester': 1});
    await gateway.validateCurriculum('i', 'c');
    await gateway.publishCurriculum('i', 'c', 3);
    await gateway.bindCohort('i', 'c', 'cohort');
    await gateway.curricula('i');
    expect(requests.map((r) => r.path), [
      '/v1/campus/institutions',
      '/v1/campus/institutions/i/units',
      '/v1/campus/institutions/i/periods',
      '/v1/campus/institutions/i/cohorts',
      '/v1/academic/institutions/i/curricula',
      '/v1/academic/institutions/i/curricula/c/courses',
      '/v1/academic/institutions/i/curricula/c/validate',
      '/v1/academic/institutions/i/curricula/c/publish',
      '/v1/academic/institutions/i/curricula/c/cohorts/cohort',
      '/v1/academic/institutions/i/curricula',
    ]);
    expect(requests[7].queryParameters['expected_version'], 3);
    expect(
      requests.every((r) => r.headers['Authorization'] == 'Bearer test'),
      isTrue,
    );
    expect(
      requests.every((r) => r.headers['Cache-Control'] == 'no-store'),
      isTrue,
    );
    expect(() => gateway.createUnit('i/../foreign', {}), throwsArgumentError);
  });

  test(
    'versioned edits and member controls use explicit methods and paths',
    () async {
      final requests = <RequestOptions>[];
      final dio = Dio(BaseOptions(baseUrl: 'https://edunova.example'));
      addTearDown(dio.close);
      dio.interceptors.add(
        InterceptorsWrapper(
          onRequest: (options, handler) {
            requests.add(options);
            handler.resolve(
              Response<dynamic>(
                requestOptions: options,
                statusCode: 200,
                data: options.method == 'GET'
                    ? <dynamic>[]
                    : <String, dynamic>{'id': 'changed'},
              ),
            );
          },
        ),
      );
      final gateway = CampusSetupGateway(
        api: ApiClient(dio: dio),
        identity: _Identity(
          AuthSession(
            accountId: 'owner',
            displayName: 'Responsable',
            accessToken: 'test',
            refreshToken: 'refresh',
            expiresAt: DateTime.utc(2030),
          ),
        ),
      );
      final rename = <String, dynamic>{
        'name': 'Corrigé',
        'expected_version': 123,
      };
      await gateway.updateInstitution('i', rename);
      await gateway.renameUnit('i', 'u', rename);
      await gateway.renamePeriod('i', 'p', rename);
      await gateway.renameCohort('i', 'c', rename);
      await gateway.members('i');
      await gateway.inviteMember('i', {'account_id': 'a', 'role': 'teacher'});
      await gateway.changeMemberRole('i', 'a', {
        'role': 'auditor',
        'expected_version': 4,
      });
      await gateway.changeMemberState('i', 'a', {
        'state': 'suspended',
        'expected_version': 5,
      });
      await gateway.addPrerequisite('i', 'c', {
        'course_id': 'one',
        'required_course_id': 'two',
      });
      await gateway.cloneCurriculum('i', 'c', {
        'effective_academic_year_id': 'y',
      });
      await gateway.retireCurriculum('i', 'c', 99);
      await gateway.reviseSubject('i', 'c', 'one', {'expected_version': 12});
      await gateway.removeSubject('i', 'c', 'one', 13);
      await gateway.removePrerequisite('i', 'c', 'one', 'two', 14);
      expect(requests.map((r) => '${r.method} ${r.path}'), [
        'PATCH /v1/campus/institutions/i',
        'PATCH /v1/campus/institutions/i/units/u',
        'PATCH /v1/campus/institutions/i/periods/p',
        'PATCH /v1/campus/institutions/i/cohorts/c',
        'GET /v1/campus/institutions/i/members',
        'POST /v1/campus/institutions/i/members/invitations',
        'PATCH /v1/campus/institutions/i/members/a/role',
        'PATCH /v1/campus/institutions/i/members/a/state',
        'POST /v1/academic/institutions/i/curricula/c/prerequisites',
        'POST /v1/academic/institutions/i/curricula/c/clone',
        'POST /v1/academic/institutions/i/curricula/c/retire',
        'PATCH /v1/academic/institutions/i/curricula/c/courses/one',
        'DELETE /v1/academic/institutions/i/curricula/c/courses/one',
        'DELETE /v1/academic/institutions/i/curricula/c/prerequisites/one/two',
      ]);
      expect(
        requests.take(4).every((r) => r.data['expected_version'] == 123),
        isTrue,
      );
      expect(requests[10].queryParameters['expected_version'], 99);
      expect(requests[11].data['expected_version'], 12);
      expect(requests[12].queryParameters['expected_version'], 13);
      expect(requests[13].queryParameters['expected_version'], 14);
      expect(
        requests.every((r) => r.headers['Cache-Control'] == 'no-store'),
        isTrue,
      );
    },
  );

  test('client role projection fails closed on unsupported and peer roles', () {
    expect(campusAssignableRoles('student'), isEmpty);
    expect(campusAssignableRoles('auditor'), isEmpty);
    expect(campusAssignableRoles('unknown'), isEmpty);
    expect(campusAssignableRoles('faculty_admin'), ['teacher', 'student']);
    expect(
      campusMayManageMember(
        {'role': 'admin', 'account_id': 'a'},
        {'role': 'rector', 'account_id': 'b'},
      ),
      isFalse,
    );
    expect(
      campusMayManageMember(
        {'role': 'owner', 'account_id': 'a'},
        {'role': 'owner', 'account_id': 'a'},
      ),
      isFalse,
    );
    expect(
      campusMayManageMember(
        {'role': 'owner', 'account_id': 'a'},
        {'role': 'student', 'account_id': 'b'},
      ),
      isTrue,
    );
  });

  test('anonymous requests never reach the transport', () async {
    final dio = Dio(BaseOptions(baseUrl: 'https://edunova.example'));
    addTearDown(dio.close);
    dio.interceptors.add(
      InterceptorsWrapper(onRequest: (_, __) => fail('Anonymous request')),
    );
    final gateway = CampusSetupGateway(
      api: ApiClient(dio: dio),
      identity: _Identity(null),
    );
    await expectLater(
      gateway.createInstitution({'name': 'Université'}),
      throwsStateError,
    );
  });

  test(
    'faculty scope includes only its active descendants and fails closed',
    () {
      final units = <CampusRow>[
        {'id': 'own', 'kind': 'faculty', 'active': true},
        {'id': 'program', 'parent_id': 'department', 'active': true},
        {'id': 'department', 'parent_id': 'own', 'active': true},
        {'id': 'other', 'kind': 'faculty', 'active': true},
        {'id': 'foreign', 'parent_id': 'other', 'active': true},
        {'id': 'inactive', 'parent_id': 'own', 'active': false},
        {'id': 'hidden', 'parent_id': 'inactive', 'active': true},
      ];
      expect(
        campusSetupScopedUnits(units, {
          'role': 'faculty_admin',
          'unit_id': 'own',
        }).map((r) => r['id']),
        unorderedEquals(['own', 'program', 'department']),
      );
      expect(campusSetupScopedUnits(units, {'role': 'faculty_admin'}), isEmpty);
    },
  );
  test(
      'published curriculum follows its initial or later year, including semesters',
      () {
    final periods = <CampusRow>[
      {
        'id': 'old',
        'kind': 'academic_year',
        'active': true,
        'starts_on': '2025-09-01',
      },
      {
        'id': 'first',
        'kind': 'academic_year',
        'active': true,
        'starts_on': '2026-09-01',
      },
      {
        'id': 'later',
        'kind': 'academic_year',
        'active': true,
        'starts_on': '2027-09-01',
      },
      {
        'id': 'semester',
        'kind': 'semester',
        'active': true,
        'parent_id': 'later',
      },
      {'id': 'cycle', 'kind': 'term', 'active': true, 'parent_id': 'cycle'},
    ];
    CampusRow cohort(
      String id,
      String period, {
      String program = 'p',
      bool active = true,
    }) =>
        {
          'id': id,
          'program_unit_id': program,
          'academic_period_id': period,
          'active': active,
        };
    final cohorts = [
      cohort('old', 'old'),
      cohort('first', 'first'),
      cohort('later', 'semester'),
      cohort('cycle', 'cycle'),
      cohort('foreign', 'later', program: 'other'),
      cohort('inactive', 'first', active: false),
    ];
    expect(
      campusSetupCompatibleCohorts(
        {'program_unit_id': 'p', 'effective_academic_year_id': 'first'},
        cohorts,
        periods,
      ).map((c) => c['id']),
      ['first', 'later'],
    );
  });
}
