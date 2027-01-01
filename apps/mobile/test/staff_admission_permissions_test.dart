import 'package:edunova/src/features/admissions/application/staff_admission_ports.dart';
import 'package:edunova/src/features/admissions/domain/admission_models.dart';
import 'package:edunova/src/features/admissions/domain/staff_admission_models.dart';
import 'package:edunova/src/features/admissions/presentation/admission_providers.dart';
import 'package:edunova/src/features/admissions/presentation/staff_campaign_pages.dart';
import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/presentation/campus_workspace_providers.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class _Workspace implements CampusWorkspaceReadPort {
  CampusWorkspaceRole role = CampusWorkspaceRole.student;
  @override
  Future<CampusWorkspace> load(String id) async => CampusWorkspace(
      institutionId: id,
      institutionName: 'Institut fictif',
      accountId: 'test',
      role: role,
      unitId: null,
      verifiedAt: DateTime.now());
}

class _Queries implements StaffAdmissionQueries {
  int reads = 0, choices = 0;
  @override
  Future<List<AdmissionCampaign>> campaigns(String institution) async {
    reads++;
    return [
      const AdmissionCampaign(
          id: 'c',
          slug: 'fiction',
          title: 'Campagne confidentielle',
          state: 'draft',
          version: 1,
          programId: 'p',
          yearId: 'y',
          curriculumId: 'm',
          opensAt: '2027-01-01',
          closesAt: '2027-02-01')
    ];
  }

  @override
  Future<List<CurriculumChoice>> curricula(String institution) async {
    choices++;
    return [];
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _Commands implements StaffAdmissionCommands {
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

Widget app(_Workspace workspace, _Queries queries) => ProviderScope(overrides: [
      campusWorkspaceQueryProvider
          .overrideWithValue(LoadCampusWorkspace(workspace)),
      staffAdmissionQueriesProvider.overrideWithValue(queries),
      staffAdmissionCommandsProvider.overrideWithValue(_Commands()),
    ], child: const MaterialApp(home: StaffCampaignsPage(id: 'i')));

void main() {
  testWidgets('student deep link refuses all staff queries before opening data',
      (tester) async {
    final workspace = _Workspace(), query = _Queries();
    await tester.pumpWidget(app(workspace, query));
    await tester.pumpAndSettle();
    expect(find.textContaining('Accès refusé'), findsOneWidget);
    expect(find.text('Campagne confidentielle'), findsNothing);
    expect(query.reads, 0);
  });
  testWidgets('revocation before a command clears the confidential list',
      (tester) async {
    final workspace = _Workspace()..role = CampusWorkspaceRole.owner,
        query = _Queries();
    await tester.pumpWidget(app(workspace, query));
    await tester.pumpAndSettle();
    expect(find.text('Campagne confidentielle'), findsOneWidget);
    workspace.role = CampusWorkspaceRole.student;
    await tester.tap(find.text('Nouvelle campagne'));
    await tester.pumpAndSettle();
    expect(query.choices, 0);
    expect(find.text('Campagne confidentielle'), findsNothing);
    expect(find.textContaining('Accès refusé'), findsOneWidget);
  });
}
