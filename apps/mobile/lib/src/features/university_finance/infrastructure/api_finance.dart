import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../../../core/network/api_client.dart';
import '../../identity/application/identity_repository.dart';
import '../../identity/infrastructure/secure_session_store.dart';
import '../application/finance_ports.dart';
import '../domain/finance_models.dart';

class ApiFinance implements FinanceReadPort, FinanceCommandPort {
  const ApiFinance(this.api, this.identity);
  final ApiClient api;
  final IdentityRepository identity;
  String _id(String? id) {
    if (id == null || !RegExp(r'^[a-zA-Z0-9_-]{1,128}$').hasMatch(id)) {
      throw const FinanceFailure('forbidden');
    }
    return Uri.encodeComponent(id);
  }

  String _base(String i, [String module = 'student-finance']) =>
      '/v1/$module/institutions/${_id(i)}';
  Future<dynamic> _call(
    String method,
    String path, [
    FinanceRow? data,
    bool bytes = false,
  ]) async {
    final revision = SecureSessionStore.sessionRevision;
    try {
      var session = await identity.currentSession();
      if (session == null) {
        throw const FinanceFailure('forbidden');
      }
      final account = session.accountId;
      if (session.accessExpired) {
        session = await identity.refresh();
      }
      if (session.accountId != account ||
          revision != SecureSessionStore.sessionRevision) {
        throw const FinanceFailure('forbidden');
      }
      final result = await api.dio.request<dynamic>(
        path,
        data: data,
        options: Options(
          method: method,
          responseType: bytes ? ResponseType.bytes : ResponseType.json,
          headers: {
            'Authorization': 'Bearer ${session.accessToken}',
            'Cache-Control': 'no-store',
            'Pragma': 'no-cache',
          },
        ),
      );
      if ((await identity.currentSession())?.accountId != account ||
          revision != SecureSessionStore.sessionRevision) {
        throw const FinanceFailure('forbidden');
      }
      return result.data;
    } on DioException catch (e) {
      final status = e.response?.statusCode;
      throw FinanceFailure(
        status == 401 || status == 403
            ? 'forbidden'
            : status == null || status >= 500
            ? 'network'
            : 'refused',
      );
    }
  }

  @override
  Future<Uint8List> receiptPdf(String i, String rid) async =>
      Uint8List.fromList(
        (await _call('GET', '${_base(i)}/receipts/${_id(rid)}/pdf', null, true))
            as List<int>,
      );
  @override
  Future<FinanceRow> board(String i) async =>
      financeRow(await _call('GET', '${_base(i)}/board'));
  @override
  Future<FinanceRow> mine(String i) async =>
      financeRow(await _call('GET', '${_base(i)}/my-finance'));
  @override
  Future<FinanceRow> detail(String i, String student) async => financeRow(
    await _call('GET', '${_base(i)}/students/${_id(student)}/finance-detail'),
  );
  @override
  Future<FinanceRow> schedule(String i, String sid) async =>
      financeRow(await _call('GET', '${_base(i)}/schedules/${_id(sid)}'));
  @override
  Future<List<FinanceRow>> operations(String i) async =>
      financeRows(await _call('GET', '${_base(i, 'payments')}/operations'));
  @override
  Future<List<FinanceRow>> units(String i) async =>
      financeRows(await _call('GET', '${_base(i, 'campus')}/units'));
  @override
  Future<List<FinanceRow>> periods(String i) async =>
      financeRows(await _call('GET', '${_base(i, 'campus')}/periods'));
  @override
  Future<void> execute(
    String i,
    FinanceCommand action,
    FinanceRow data, {
    String? target,
  }) async {
    final base = _base(i);
    final path = switch (action) {
      FinanceCommand.schedule => '$base/schedules',
      FinanceCommand.fee => '$base/schedules/${_id(target)}/items',
      FinanceCommand.publish => '$base/schedules/${_id(target)}/publish',
      FinanceCommand.assess => '$base/schedules/${_id(target)}/assess',
      FinanceCommand.openCash => '$base/cash-sessions/open',
      FinanceCommand.closeCash => '$base/cash-sessions/close',
      FinanceCommand.payment => '$base/payments',
      FinanceCommand.refund => '$base/receipts/${_id(target)}/refund',
      FinanceCommand.credit => '$base/credits',
      FinanceCommand.sponsor => '$base/sponsors',
      FinanceCommand.applySponsor => '$base/sponsors/${_id(target)}/apply',
      FinanceCommand.plan => '$base/payment-plans',
      FinanceCommand.observe =>
        '${_base(i, 'payments')}/intents/${_id(target)}/provider-observation',
      FinanceCommand.reconcile =>
        '${_base(i, 'payments')}/intents/${_id(target)}/reconcile',
      FinanceCommand.cancel =>
        '${_base(i, 'payments')}/intents/${_id(target)}/cancel',
    };
    await _call('POST', path, data);
  }
}
