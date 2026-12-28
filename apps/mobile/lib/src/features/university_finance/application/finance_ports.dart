import 'dart:typed_data';

import '../domain/finance_models.dart';

abstract interface class FinanceReadPort {
  Future<Uint8List> receiptPdf(String institution, String receipt);
  Future<FinanceRow> board(String institution);
  Future<FinanceRow> mine(String institution);
  Future<FinanceRow> detail(String institution, String student);
  Future<FinanceRow> schedule(String institution, String schedule);
  Future<List<FinanceRow>> operations(String institution);
  Future<List<FinanceRow>> units(String institution);
  Future<List<FinanceRow>> periods(String institution);
}

abstract interface class FinanceCommandPort {
  Future<void> execute(
    String institution,
    FinanceCommand action,
    FinanceRow data, {
    String? target,
  });
}
