import 'dart:async';

import 'package:edunova/src/core/di/providers.dart';
import 'package:edunova/src/core/network/api_client.dart';
import 'package:edunova/src/features/campus/presentation/campus_page.dart';
import 'package:edunova/src/features/campus_intelligence/infrastructure/campus_intelligence_gateway.dart';
import 'package:edunova/src/features/commerce/domain/combined_access.dart';
import 'package:edunova/src/features/identity/application/identity_repository.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class _NoSession implements IdentityRepository {
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _Gateway extends CampusIntelligenceGateway {
  _Gateway({this.role = 'student', this.state = 'invited', this.institutionState = 'active'})
      : super(api: ApiClient(), identity: _NoSession());
  final String role, institutionState;
  String state;
  int acceptCalls = 0;
  final acceptResult = Completer<Map<String, dynamic>>();
  Map<String, dynamic>? invitation;

  @override
  Future<List<Map<String, dynamic>>> institutions() async => [{
    'institution': {'id': 'campus-1', 'name': 'Institut fictif', 'state': institutionState},
    'membership': {'role': role, 'state': state, 'unit_id': 'faculty-1'},
  }];

  @override
  Future<Map<String, dynamic>> acceptInvitation(String iid) async {
    expect(iid, 'campus-1');
    acceptCalls++;
    final result = await acceptResult.future;
    state = 'active';
    return result;
  }

  @override
  Future<Map<String, dynamic>> inviteMember(String iid, {
    required String accountId, required String role, String? unitId,
  }) async {
    invitation = {'institution': iid, 'account': accountId, 'role': role, 'unit': unitId};
    return {'state': 'invited'};
  }
}

Widget _app(_Gateway gateway) => ProviderScope(overrides: [
  campusIntelligenceGatewayProvider.overrideWithValue(gateway),
  campusVerifiedAlumniProvider.overrideWith((ref) async => []),
  campusCombinedAccessProvider.overrideWith((ref, id) async =>
    const CombinedAccessView(personalPremium: false, campusAccess: true)),
], child: const MaterialApp(home: CampusPage()));

void main() {
  testWidgets('student accepts once; tools only unlock after server refresh', (tester) async {
    final gateway = _Gateway();
    await tester.pumpWidget(_app(gateway));
    await tester.pumpAndSettle();
    expect(find.text('Étudiant · Invitation en attente'), findsOneWidget);
    expect(find.text('Cours et TP'), findsNothing);
    await tester.tap(find.text('Accepter l’invitation'));
    await tester.pump();
    final pending = tester.widget<FilledButton>(find.widgetWithText(FilledButton, 'Acceptation…'));
    expect(pending.onPressed, isNull);
    expect(gateway.acceptCalls, 1);
    expect(find.text('Cours et TP'), findsNothing);
    gateway.acceptResult.complete({'state': 'active'});
    await tester.pumpAndSettle();
    expect(find.text('Étudiant · Accès actif'), findsOneWidget);
    expect(find.text('Cours et TP'), findsOneWidget);
    expect(find.text('Inviter un membre'), findsNothing);
    expect(find.text('Organisation académique'), findsNothing);
  });

  testWidgets('acceptance failure remains invited and retryable', (tester) async {
    final gateway = _Gateway(role: 'teacher');
    await tester.pumpWidget(_app(gateway));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Accepter l’invitation'));
    await tester.pump();
    gateway.acceptResult.completeError(StateError('network'));
    await tester.pumpAndSettle();
    expect(find.text('Enseignant · Invitation en attente'), findsOneWidget);
    expect(find.textContaining('Opération non confirmée'), findsOneWidget);
    expect(find.text('Cours et TP'), findsNothing);
    expect(tester.widget<FilledButton>(find.widgetWithText(FilledButton, 'Accepter l’invitation')).onPressed, isNotNull);
  });

  testWidgets('suspended institution offers no invitation action', (tester) async {
    await tester.pumpWidget(_app(_Gateway(institutionState: 'suspended')));
    await tester.pumpAndSettle();
    expect(find.textContaining('Établissement indisponible'), findsOneWidget);
    expect(find.text('Accepter l’invitation'), findsNothing);
    expect(find.text('Cours et TP'), findsNothing);
  });

  testWidgets('faculty administrator can invite only within faculty', (tester) async {
    final gateway = _Gateway(role: 'faculty_admin', state: 'active');
    await tester.pumpWidget(_app(gateway));
    await tester.pumpAndSettle();
    expect(find.text('Organisation académique'), findsOneWidget);
    await tester.ensureVisible(find.text('Inviter un membre'));
    await tester.tap(find.text('Inviter un membre'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextFormField), 'student-1');
    await tester.tap(find.widgetWithText(FilledButton, 'Inviter'));
    await tester.pumpAndSettle();
    expect(gateway.invitation, {
      'institution': 'campus-1', 'account': 'student-1',
      'role': 'student', 'unit': 'faculty-1',
    });
  });
}
