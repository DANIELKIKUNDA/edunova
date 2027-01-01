import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:flutter_test/flutter_test.dart';

CampusWorkspace _context(CampusWorkspaceRole role, {String? unitId}) =>
    CampusWorkspace(
      institutionId: 'i1',
      institutionName: 'Institut',
      accountId: 'a1',
      role: role,
      unitId: unitId,
      verifiedAt: DateTime(2026, 12, 28),
    );

class _Reader implements CampusWorkspaceReadPort {
  _Reader(this.answer);
  final CampusWorkspace answer;
  int calls = 0;
  @override
  Future<CampusWorkspace> load(String institutionId) async {
    calls++;
    return answer;
  }
}

void main() {
  const common = {
    CampusWorkspaceAction.campusServices,
    CampusWorkspaceAction.physicalLibrary,
    CampusWorkspaceAction.events,
    CampusWorkspaceAction.alumni,
  };
  const academicAdmin = {
    ...common,
    CampusWorkspaceAction.finance,
    CampusWorkspaceAction.teachingManagement,
    CampusWorkspaceAction.organization,
    CampusWorkspaceAction.admissions,
    CampusWorkspaceAction.admissionQueue,
    CampusWorkspaceAction.admissionCommittees,
    CampusWorkspaceAction.studentSearch,
    CampusWorkspaceAction.studentRecords,
    CampusWorkspaceAction.inviteMember,
    CampusWorkspaceAction.academicRooms,
    CampusWorkspaceAction.institutionalDashboard,
  };

  test(
    'all eleven server roles offer only implemented role-appropriate actions',
    () {
      final expected = {
        CampusWorkspaceRole.owner: {
          ...academicAdmin,
          CampusWorkspaceAction.jury,
          CampusWorkspaceAction.resits,
          CampusWorkspaceAction.renewLicense,
        },
        CampusWorkspaceRole.rector: {
          ...academicAdmin,
          CampusWorkspaceAction.jury,
          CampusWorkspaceAction.resits,
          CampusWorkspaceAction.renewLicense,
        },
        CampusWorkspaceRole.admin: {
          ...academicAdmin,
          CampusWorkspaceAction.renewLicense,
        },
        CampusWorkspaceRole.academicAdmin: {
          ...academicAdmin,
          CampusWorkspaceAction.jury,
          CampusWorkspaceAction.resits,
        },
        CampusWorkspaceRole.facultyAdmin: {
          ...common,
          CampusWorkspaceAction.teachingManagement,
          CampusWorkspaceAction.organization,
          CampusWorkspaceAction.admissions,
          CampusWorkspaceAction.admissionQueue,
          CampusWorkspaceAction.admissionCommittees,
          CampusWorkspaceAction.inviteMember,
          CampusWorkspaceAction.institutionalDashboard,
        },
        CampusWorkspaceRole.teacher: {
          ...common,
          CampusWorkspaceAction.resits,
          CampusWorkspaceAction.courses,
          CampusWorkspaceAction.teachingManagement,
          CampusWorkspaceAction.pedagogicalDashboard,
          CampusWorkspaceAction.admissionCommittees,
        },
        CampusWorkspaceRole.student: {
          ...common,
          CampusWorkspaceAction.finance,
          CampusWorkspaceAction.jury,
          CampusWorkspaceAction.resits,
          CampusWorkspaceAction.courses,
          CampusWorkspaceAction.teachingManagement,
          CampusWorkspaceAction.myStudentRecord,
        },
        CampusWorkspaceRole.auditor: {
          ...common,
          CampusWorkspaceAction.finance,
          CampusWorkspaceAction.memberDirectory,
          CampusWorkspaceAction.institutionalDashboard,
        },
        CampusWorkspaceRole.cashier: {
          ...common,
          CampusWorkspaceAction.finance,
          CampusWorkspaceAction.studentSearch,
        },
        CampusWorkspaceRole.registrar: {
          ...common,
          CampusWorkspaceAction.admissionQueue,
          CampusWorkspaceAction.studentSearch,
          CampusWorkspaceAction.studentRecords,
        },
        CampusWorkspaceRole.financeOfficer: {
          ...common,
          CampusWorkspaceAction.studentSearch,
          CampusWorkspaceAction.finance,
        },
      };
      expect(expected.keys.toSet(), CampusWorkspaceRole.values.toSet());
      for (final role in CampusWorkspaceRole.values) {
        final actions = CampusWorkspacePolicy.actions(
          _context(
            role,
            unitId: role == CampusWorkspaceRole.facultyAdmin ? 'f1' : null,
          ),
        );
        expect(actions, unorderedEquals(expected[role]!), reason: role.name);
        expect(actions.length, actions.toSet().length);
        expect(CampusWorkspaceRole.fromWire(role.wireValue), role);
      }
      expect(CampusWorkspaceRole.fromWire('platform_admin'), isNull);
    },
  );

  test('the boxes ticked by the institution decide, not the role', () {
    final workspace = CampusWorkspace(
      institutionId: 'i1',
      institutionName: 'Institut',
      accountId: 'a1',
      role: CampusWorkspaceRole.teacher,
      unitId: null,
      verifiedAt: DateTime(2026, 12, 28),
      titles: const ['Chef de section soir'],
      permissions: const {'student.open', 'settings.holds'},
    );
    final actions = CampusWorkspacePolicy.actions(workspace);
    expect(actions, contains(CampusWorkspaceAction.studentSearch));
    expect(actions, contains(CampusWorkspaceAction.accessSettings));
    expect(actions, isNot(contains(CampusWorkspaceAction.finance)));
    expect(actions, isNot(contains(CampusWorkspaceAction.studentRecords)));
    expect(actions.length, actions.toSet().length);
    expect(
        workspace.sameAuthorization(_context(CampusWorkspaceRole.teacher)),
        isFalse);
  });

  test('faculty administrator without a unit fails closed', () async {
    final reader = _Reader(_context(CampusWorkspaceRole.facultyAdmin));
    expect(CampusWorkspacePolicy.actions(reader.answer), isEmpty);
    await expectLater(
      LoadCampusWorkspace(reader)('i1'),
      throwsA(
        isA<CampusWorkspaceException>().having(
          (error) => error.failure,
          'failure',
          CampusWorkspaceFailure.forbidden,
        ),
      ),
    );
  });

  test(
    'query rejects malformed or mismatched tenant before granting access',
    () async {
      final reader = _Reader(_context(CampusWorkspaceRole.owner));
      await expectLater(
        LoadCampusWorkspace(reader)('../other'),
        throwsA(isA<CampusWorkspaceException>()),
      );
      expect(reader.calls, 0);
      await expectLater(
        LoadCampusWorkspace(reader)('other'),
        throwsA(isA<CampusWorkspaceException>()),
      );
      expect(reader.calls, 1);
    },
  );

  test('role or scope change cannot preserve previous authorization', () {
    final before = _context(CampusWorkspaceRole.facultyAdmin, unitId: 'f1');
    expect(
      before.sameAuthorization(
        _context(CampusWorkspaceRole.facultyAdmin, unitId: 'f1'),
      ),
      isTrue,
    );
    expect(
      before.sameAuthorization(
        _context(CampusWorkspaceRole.facultyAdmin, unitId: 'f2'),
      ),
      isFalse,
    );
    expect(
      before.sameAuthorization(_context(CampusWorkspaceRole.student)),
      isFalse,
    );
  });
}
