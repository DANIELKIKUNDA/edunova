import 'package:dio/dio.dart';
import 'package:edunova/src/core/network/api_client.dart';
import 'package:edunova/src/features/campus/infrastructure/campus_setup_gateway.dart';
import 'package:edunova/src/features/campus/presentation/campus_setup_page.dart';
import 'package:edunova/src/features/identity/application/identity_repository.dart';
import 'package:edunova/src/features/identity/domain/auth_session.dart';
import 'package:edunova/src/features/identity/infrastructure/secure_session_store.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

class _Identity implements IdentityRepository {
  @override Future<AuthSession?> currentSession() async => SecureSessionStore().read();
  @override dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(() async {
    FlutterSecureStorage.setMockInitialValues({});
    await SecureSessionStore().save(AuthSession(accountId: 'owner', displayName: 'Responsable',
      accessToken: 'test', refreshToken: 'refresh', expiresAt: DateTime.utc(2030)));
  });

  testWidgets('direct setup URL cannot open another institution or a student role', (tester) async {
    final dio = Dio(BaseOptions(baseUrl: 'https://edunova.example'));
    addTearDown(dio.close);
    final seen = <String>[];
    dio.interceptors.add(InterceptorsWrapper(onRequest: (options, handler) {
      seen.add(options.path);
      handler.resolve(Response<dynamic>(requestOptions: options, statusCode: 200, data: [
        {'institution': {'id': 'mine', 'state': 'active', 'name': 'Mine'},
          'membership': {'state': 'active', 'role': 'student'}},
      ]));
    }));
    final gateway = CampusSetupGateway(api: ApiClient(dio: dio), identity: _Identity());
    await tester.pumpWidget(ProviderScope(overrides: [campusSetupGatewayProvider.overrideWithValue(gateway)],
      child: const MaterialApp(home: CampusSetupPage(institutionId: 'mine'))));
    await tester.pumpAndSettle();
    expect(find.textContaining('Accès refusé'), findsOneWidget);
    expect(find.text('1. Structure académique'), findsNothing);
    expect(seen, ['/v1/campus/me/institutions']);
  });
}
