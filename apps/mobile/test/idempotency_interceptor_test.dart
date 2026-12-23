import 'package:dio/dio.dart';
import 'package:edunova/src/core/network/idempotency_interceptor.dart';
import 'package:flutter_test/flutter_test.dart';

class _Server extends Interceptor {
  final keys = <String?>[];
  int status = 200;

  @override
  void onRequest(RequestOptions options, RequestInterceptorHandler handler) {
    keys.add(options.headers['Idempotency-Key'] as String?);
    final response = Response<dynamic>(requestOptions: options, statusCode: status);
    if (status < 400) {
      handler.resolve(response, true);
    } else {
      handler.reject(DioException(requestOptions: options, response: response), true);
    }
  }
}

void main() {
  late _Server server;
  late Dio dio;

  setUp(() {
    server = _Server();
    dio = Dio(BaseOptions(baseUrl: 'http://test'))
      ..interceptors.addAll([IdempotencyInterceptor(), server]);
  });

  Future<void> send() async {
    try {
      await dio.post('/notes', data: {'title': 'a'});
    } on DioException catch (_) {}
  }

  test('keeps the key while the outcome is unknown', () async {
    server.status = 500;
    await send();
    server.status = 200;
    await send();
    expect(server.keys[0], isNotNull);
    expect(server.keys[1], server.keys[0]);
  });

  test('uses a new key after a definitive answer', () async {
    await send();
    await send();
    expect(server.keys[1], isNot(server.keys[0]));
  });

  test('leaves reads alone', () async {
    await dio.get('/notes');
    expect(server.keys.single, isNull);
  });
}
