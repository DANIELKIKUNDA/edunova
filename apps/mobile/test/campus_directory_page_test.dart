import 'package:edunova/src/features/campus/application/load_campus_directory.dart';
import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_directory.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/presentation/campus_directory_page.dart';
import 'package:edunova/src/features/campus/presentation/campus_workspace_providers.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class _Reader implements CampusDirectoryReadPort {
  CampusWorkspaceFailure? failure;
  @override
  Future<CampusDirectory> loadDirectory(String institutionId) async {
    if (failure != null) throw CampusWorkspaceException(failure!);
    return CampusDirectory(
      workspace: CampusWorkspace(
        institutionId: institutionId,
        institutionName: 'Université fictive',
        accountId: 'audit-account',
        role: CampusWorkspaceRole.auditor,
        unitId: null,
        verifiedAt: DateTime(2026, 12, 28),
      ),
      members: const [
        CampusDirectoryMember(
            accountId: 'audit-account',
            role: CampusWorkspaceRole.auditor,
            state: CampusDirectoryMemberState.active,
            unitId: null),
        CampusDirectoryMember(
            accountId: 'teacher-z',
            role: CampusWorkspaceRole.teacher,
            state: CampusDirectoryMemberState.suspended,
            unitId: 'faculty-1'),
      ],
    );
  }
}

Widget _app(_Reader reader) => ProviderScope(
      overrides: [
        campusDirectoryQueryProvider
            .overrideWithValue(LoadCampusDirectory(reader)),
      ],
      child: const MaterialApp(home: CampusDirectoryPage(institutionId: 'i1')),
    );

void main() {
  testWidgets(
      'auditor reads and filters real projection with no mutation controls',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(400, 820));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    await tester.pumpWidget(_app(_Reader()));
    await tester.pumpAndSettle();
    expect(find.text('Auditeur · Lecture seule'), findsOneWidget);
    expect(find.text('2 sur 2 membres'), findsOneWidget);
    expect(find.text('Inviter un membre'), findsNothing);
    expect(find.text('Enregistrer'), findsNothing);
    await tester.enterText(find.byType(TextField), 'enseignant');
    await tester.pumpAndSettle();
    expect(find.text('1 sur 2 membres'), findsOneWidget);
    expect(find.text('audit-account'), findsNothing);
    await tester.ensureVisible(find.text('teacher-z'));
    await tester.pumpAndSettle();
    expect(find.text('teacher-z').hitTestable(), findsOneWidget);
    expect(find.text('Enseignant · Accès suspendu'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('network or revocation clears old rows and retry reloads',
      (tester) async {
    final reader = _Reader();
    await tester.pumpWidget(_app(reader));
    await tester.pumpAndSettle();
    expect(find.text('Université fictive'), findsOneWidget);
    reader.failure = CampusWorkspaceFailure.unavailable;
    await tester.tap(find.byTooltip('Actualiser l’annuaire'));
    await tester.pumpAndSettle();
    expect(find.text('Connexion nécessaire'), findsOneWidget);
    expect(find.text('Université fictive'), findsNothing);
    expect(find.text('teacher-z'), findsNothing);
    reader.failure = CampusWorkspaceFailure.forbidden;
    await tester.tap(find.text('Réessayer'));
    await tester.pumpAndSettle();
    expect(find.text('Accès institutionnel non autorisé'), findsOneWidget);
    reader.failure = null;
    await tester.tap(find.text('Réessayer'));
    await tester.pumpAndSettle();
    expect(find.text('Université fictive'), findsOneWidget);
  });
}
