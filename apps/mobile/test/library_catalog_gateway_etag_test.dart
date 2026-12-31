import 'package:dio/dio.dart';
import 'package:edunova/src/core/network/api_client.dart';
import 'package:edunova/src/features/identity/application/identity_repository.dart';
import 'package:edunova/src/features/identity/domain/auth_session.dart';
import 'package:edunova/src/features/library/infrastructure/api_library_gateway.dart';
import 'package:flutter_test/flutter_test.dart';

class _AnonymousIdentity implements IdentityRepository {
  @override
  Future<AuthSession?> currentSession() async => null;
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  test('anonymous catalog can reuse its ETag on a low-bandwidth refresh', () async {
    final dio = Dio(BaseOptions(baseUrl: 'https://edunova.example'));
    addTearDown(dio.close);
    final requests = <RequestOptions>[];
    dio.interceptors.add(InterceptorsWrapper(onRequest: (options, handler) {
      requests.add(options);
      handler.resolve(Response<dynamic>(requestOptions: options,
        statusCode: 304));
    }));
    final gateway = ApiLibraryGateway(api: ApiClient(dio: dio),
      identity: _AnonymousIdentity());
    final result = await gateway.loadCatalogPage(ifNoneMatch: 'catalog-version');
    expect(requests.single.headers['If-None-Match'], 'catalog-version');
    expect(requests.single.headers['Authorization'], isNull);
    expect(result.notModified, isTrue);
    expect(result.courses, isEmpty);
  });
}
