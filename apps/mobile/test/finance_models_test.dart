import 'package:flutter_test/flutter_test.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/university_finance/domain/finance_models.dart';

void main() {
  test('minor units avoid floating arithmetic and reject extra decimals', () {
    expect(financeMinor('10,01'), 1001);
    expect(financeMinor('0.1'), 10);
    expect(financeAmount(1001, 'USD'), '10,01 USD');
    expect(() => financeMinor('1.005'), throwsA(isA<FinanceFailure>()));
    expect(() => financeMinor('-2'), throwsA(isA<FinanceFailure>()));
  });
  test('cashier cannot manage finance; student reads private account', () {
    expect(FinancePolicy.cashier(CampusWorkspaceRole.cashier), isTrue);
    expect(FinancePolicy.manage(CampusWorkspaceRole.cashier), isFalse);
    expect(FinancePolicy.read(CampusWorkspaceRole.student), isTrue);
    expect(FinancePolicy.cashier(CampusWorkspaceRole.student), isFalse);
    expect(FinancePolicy.read(CampusWorkspaceRole.teacher), isFalse);
  });
}
