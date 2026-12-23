import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:uuid/uuid.dart';

/// Gives every write an `Idempotency-Key`.
///
/// The same request keeps its key while its outcome is unknown (still running,
/// timeout, server error), so a double tap or a retry runs only once. A
/// definitive answer frees the key: repeating the action later is a new action.
class IdempotencyInterceptor extends Interceptor {
  IdempotencyInterceptor({DateTime Function()? now}) : _now = now ?? DateTime.now;

  static const header = 'Idempotency-Key';
  static const _extra = 'idempotency_fingerprint';
  static const _lifetime = Duration(minutes: 10);
  static const _writes = {'POST', 'PUT', 'PATCH', 'DELETE'};

  final DateTime Function() _now;
  final Map<String, ({String key, DateTime at})> _pending = {};

  @override
  void onRequest(RequestOptions options, RequestInterceptorHandler handler) {
    final fingerprint = _fingerprint(options);
    final hasKey = options.headers.keys.any((name) => name.toLowerCase() == header.toLowerCase());
    if (fingerprint != null && !hasKey) {
      _pending.removeWhere((_, entry) => _now().difference(entry.at) > _lifetime);
      final entry = _pending[fingerprint] ??= (key: const Uuid().v4(), at: _now());
      options.headers[header] = entry.key;
      options.extra[_extra] = fingerprint;
    }
    handler.next(options);
  }

  @override
  void onResponse(Response<dynamic> response, ResponseInterceptorHandler handler) {
    _pending.remove(response.requestOptions.extra[_extra]);
    handler.next(response);
  }

  @override
  void onError(DioException err, ErrorInterceptorHandler handler) {
    final status = err.response?.statusCode;
    if (status != null && status < 500 && status != 409) {
      _pending.remove(err.requestOptions.extra[_extra]);
    }
    handler.next(err);
  }

  /// Null when the request is not a write or its body cannot be compared.
  String? _fingerprint(RequestOptions options) {
    final method = options.method.toUpperCase();
    if (!_writes.contains(method)) return null;
    final data = options.data;
    if (data is FormData || data is Stream) return null;
    final String body;
    try {
      body = jsonEncode(data);
    } on JsonUnsupportedObjectError {
      return null;
    }
    // The account is part of it: two users of one device never share a key.
    return '${options.headers['Authorization']}|$method|${options.uri}|$body';
  }
}
