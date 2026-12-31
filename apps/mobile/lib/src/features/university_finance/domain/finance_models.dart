import '../../campus/domain/campus_workspace.dart';

typedef FinanceRow = Map<String, dynamic>;
FinanceRow financeRow(Object? raw) => Map<String, dynamic>.from(raw as Map);
List<FinanceRow> financeRows(Object? raw) =>
    (raw as List? ?? const []).map(financeRow).toList();

enum FinanceCommand {
  schedule,
  fee,
  publish,
  assess,
  openCash,
  closeCash,
  payment,
  refund,
  credit,
  sponsor,
  applySponsor,
  plan,
  observe,
  reconcile,
  cancel,
}

class FinanceFailure implements Exception {
  const FinanceFailure(this.code);
  final String code;
}

class FinancePolicy {
  static bool _ticked(CampusWorkspace w, String permission, bool byRole) =>
      w.role != CampusWorkspaceRole.student && w.permissions != null
          ? w.may(permission)
          : byRole;
  static bool manageIn(CampusWorkspace w) =>
      _ticked(w, 'finance.assess', manage(w.role));
  static bool cashierIn(CampusWorkspace w) =>
      _ticked(w, 'finance.collect', cashier(w.role));
  static bool readIn(CampusWorkspace w) =>
      _ticked(w, 'finance.view', read(w.role));
  static bool reconciliationIn(CampusWorkspace w) =>
      _ticked(w, 'finance.online_view', reconciliation(w.role));
  static bool manage(CampusWorkspaceRole role) => const {
    CampusWorkspaceRole.owner,
    CampusWorkspaceRole.rector,
    CampusWorkspaceRole.admin,
    CampusWorkspaceRole.financeOfficer,
  }.contains(role);
  static bool cashier(CampusWorkspaceRole role) =>
      manage(role) || role == CampusWorkspaceRole.cashier;
  static bool read(CampusWorkspaceRole role) =>
      cashier(role) ||
      const {
        CampusWorkspaceRole.student,
        CampusWorkspaceRole.academicAdmin,
        CampusWorkspaceRole.auditor,
      }.contains(role);
  static bool reconciliation(CampusWorkspaceRole role) =>
      read(role) &&
      role != CampusWorkspaceRole.cashier &&
      role != CampusWorkspaceRole.student;
}

/// Convert decimals without floating-point arithmetic; API amounts are minor units.
int financeMinor(String input) {
  final text = input.trim().replaceAll(',', '.');
  if (!RegExp(r'^\d{1,8}(\.\d{1,2})?$').hasMatch(text)) {
    throw const FinanceFailure('amount');
  }
  final parts = text.split('.');
  final result =
      int.parse(parts.first) * 100 +
      (parts.length == 2 ? int.parse(parts[1].padRight(2, '0')) : 0);
  if (result > 2147483647) {
    throw const FinanceFailure('amount');
  }
  return result;
}

String financeAmount(int amount, String currency) {
  final sign = amount < 0 ? '−' : '';
  final whole = amount.abs() ~/ 100;
  final fraction = (amount.abs() % 100).toString().padLeft(2, '0');
  final grouped = whole.toString().replaceAllMapped(
    RegExp(r'(\d)(?=(\d{3})+$)'),
    (m) => '${m[1]}\u202f',
  );
  return '$sign$grouped,$fraction $currency';
}

String financeState(Object? value) => switch (value) {
  'current' => 'Non échues',
  '1_30' => '1 à 30 jours',
  '31_60' => '31 à 60 jours',
  '61_90' => '61 à 90 jours',
  '90_plus' => 'Plus de 90 jours',
  'cash' => 'Espèces',
  'mobile_money' => 'Mobile Money',
  'sandbox' => 'Bac à sable',
  'not_found' => 'Introuvable',
  'draft' => 'Brouillon',
  'published' => 'Publié',
  'paid' => 'Soldé',
  'open' => 'Ouvert',
  'closed' => 'Clôturé',
  'partial' => 'Partiel',
  'pending' => 'En attente',
  'succeeded' => 'Confirmé par fournisseur',
  'failed' => 'Échec',
  'cancelled' => 'Annulé',
  'expired' => 'Expiré',
  'active' => 'Actif',
  'charge' => 'Dette',
  'payment' => 'Encaissement',
  'refund' => 'Annulation',
  'scholarship' => 'Bourse',
  'discount' => 'Remise',
  'sponsor' => 'Prise en charge',
  _ => value.toString(),
};

/// Render ISO date/time without exposing storage format or subsecond precision.
String financeDate(Object? value, {bool time = false}) {
  if (value == null) return '—';
  final dt = DateTime.tryParse(value.toString());
  if (dt == null) return '—';
  final local = dt.isUtc ? dt.toLocal() : dt;
  String two(int n) => n.toString().padLeft(2, '0');
  final day = '${two(local.day)}/${two(local.month)}/${local.year}';
  return time ? '$day à ${two(local.hour)}:${two(local.minute)}' : day;
}
