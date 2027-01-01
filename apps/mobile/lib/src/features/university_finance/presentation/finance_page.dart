import 'package:pdfrx/pdfrx.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:uuid/uuid.dart';

import '../../../core/di/providers.dart';
import '../../campus/domain/campus_workspace.dart';
import '../../campus/presentation/campus_workspace_providers.dart';
import '../../identity/infrastructure/secure_session_store.dart';
import '../../university_pedagogy/presentation/secure_board.dart'
    show backToWorkspace;
import '../application/finance_ports.dart';
import '../domain/finance_models.dart';
import '../infrastructure/api_finance.dart';
import '../infrastructure/receipt_file_export.dart';

final _api = Provider<ApiFinance>(
  (ref) => ApiFinance(
    ref.watch(apiClientProvider),
    ref.watch(identityRepositoryProvider),
  ),
);
final financeReadProvider = Provider<FinanceReadPort>((ref) => ref.watch(_api));
final financeCommandProvider = Provider<FinanceCommandPort>(
  (ref) => ref.watch(_api),
);
typedef _Field = ({
  String key,
  String label,
  List<FinanceRow>? options,
  String? initial,
  bool optional,
});
_Field field(
  String key,
  String label, {
  List<FinanceRow>? options,
  String? initial,
  bool optional = false,
}) => (
  key: key,
  label: label,
  options: options,
  initial: initial,
  optional: optional,
);
final _currencies = <FinanceRow>[
  {'id': 'CDF', 'name': 'Franc congolais (CDF)'},
  {'id': 'USD', 'name': 'Dollar américain (USD)'},
];
List<FinanceRow> choices(List<FinanceRow> rows, String label) => [
  for (final r in rows) {'id': r['id'], 'name': r[label]},
];

class FinancePage extends ConsumerStatefulWidget {
  const FinancePage(
      {super.key, required this.institutionId, this.section, this.studentId});
  final String institutionId;

  /// Where a link opens the page: see [sections].
  final String? section, studentId;
  static const sections = {
    'recouvrement': 0,
    'frais': 1,
    'caisse': 2,
    'mobile': 4
  };
  @override
  ConsumerState<FinancePage> createState() => _FinancePageState();
}

class _FinancePageState extends ConsumerState<FinancePage>
    with WidgetsBindingObserver {
  CampusWorkspace? workspace;
  FinanceRow? board, detail, schedule;
  List<FinanceRow> units = [], periods = [], operations = [];
  String? selectedStudent, selectedSchedule, message;
  int epoch = 0;
  late int section = FinancePage.sections[widget.section] ?? 0;
  BuildContext? receiptDialogContext;
  bool busy = true;
  String search = '';
  String get iid => widget.institutionId;
  FinanceReadPort get read => ref.read(financeReadProvider);
  bool get current =>
      mounted &&
      workspace != null &&
      workspace!.sessionRevision == SecureSessionStore.sessionRevision;
  CampusWorkspaceRole? get role => workspace?.role;
  bool get manage => workspace != null && FinancePolicy.manageIn(workspace!);
  bool get cash => workspace != null && FinancePolicy.cashierIn(workspace!);
  /// One box per gesture; with an older server the former rule stands.
  bool can(String permission, bool byRole) => workspace?.permissions == null
      ? byRole
      : workspace!.may(permission);
  bool get student => role == CampusWorkspaceRole.student;
  @override
  void initState() {
    super.initState();
    selectedStudent = widget.studentId;
    WidgetsBinding.instance.addObserver(this);
    Future.microtask(reload);
  }

  @override
  void dispose() {
    epoch++;
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (!mounted) return;
    if (state == AppLifecycleState.resumed) {
      reload();
    } else if (state == AppLifecycleState.paused ||
        state == AppLifecycleState.hidden) {
      epoch++;
      final preview = receiptDialogContext;
      if (preview != null && preview.mounted) Navigator.of(preview).pop();
      receiptDialogContext = null;
      setState(() {
        workspace = null;
        board = null;
        detail = null;
        schedule = null;
        units = [];
        periods = [];
        operations = [];
        busy = true;
      });
    }
  }

  Future<void> reload({String? notice}) async {
    final gen = ++epoch;
    if (!mounted) return;
    setState(() {
      busy = true;
      workspace = null;
      board = null;
      detail = null;
      schedule = null;
      operations = [];
      message = notice;
    });
    try {
      final w = await ref.read(campusWorkspaceQueryProvider)(iid);
      if (!FinancePolicy.readIn(w)) throw const FinanceFailure('forbidden');
      final own = w.role == CampusWorkspaceRole.student;
      final b = own ? null : await read.board(iid);
      final d = own
          ? await read.mine(iid)
          : selectedStudent == null
          ? null
          : await read.detail(iid, selectedStudent!);
      final s = own || selectedSchedule == null
          ? null
          : await read.schedule(iid, selectedSchedule!);
      final u = own ? <FinanceRow>[] : await read.units(iid);
      final p = own ? <FinanceRow>[] : await read.periods(iid);
      final o = FinancePolicy.reconciliationIn(w)
          ? await read.operations(iid)
          : <FinanceRow>[];
      final fresh = await ref.read(campusWorkspaceQueryProvider)(iid);
      if (!w.sameAuthorization(fresh)) throw const FinanceFailure('forbidden');
      if (!mounted || gen != epoch) return;
      setState(() {
        workspace = w;
        board = b;
        detail = d;
        schedule = s;
        units = u;
        periods = p;
        operations = o;
        busy = false;
      });
    } catch (e) {
      if (mounted && gen == epoch)
        setState(() {
          busy = false;
          message = error(e);
        });
    }
  }

  String error(Object e) => e is FinanceFailure
      ? switch (e.code) {
          'forbidden' => 'Accès refusé ou session modifiée.',
          'amount' => 'Montant invalide. Maximum deux décimales.',
          'network' => 'Connexion indisponible. Aucun succès confirmé. Vérifiez la référence avant de recommencer.',
          _ => 'Opération refusée : vérifiez les données et les prérequis.',
        }
      : 'Impossible de vérifier les données. Reconnectez-vous.';
  Future<FinanceRow?> form(String title, List<_Field> fields) async {
    final gen = epoch;
    final result = await showDialog<FinanceRow>(
      context: context,
      builder: (_) => _FinanceDialog(title, fields),
    );
    return !mounted || gen != epoch || !current ? null : result;
  }

  Future<void> submit(
    FinanceCommand op,
    FinanceRow data, {
    String? target,
  }) async {
    if (busy || !current) return;
    final w = workspace!;
    final gen = epoch;
    setState(() => busy = true);
    String result;
    try {
      final fresh = await ref.read(campusWorkspaceQueryProvider)(iid);
      if (!mounted || gen != epoch || !w.sameAuthorization(fresh))
        throw const FinanceFailure('forbidden');
      await ref
          .read(financeCommandProvider)
          .execute(iid, op, data, target: target);
      result = 'Enregistré par le serveur.';
    } catch (e) {
      result = error(e);
      if (op == FinanceCommand.payment)
        result += ' Référence : ${data['external_reference']}';
    }
    if (mounted && gen == epoch) await reload(notice: result);
  }

  Future<void> edit(
    String title,
    FinanceCommand op,
    List<_Field> fields,
    FinanceRow Function(FinanceRow) convert, {
    String? target,
  }) async {
    final row = await form(title, fields);
    if (row == null) return;
    try {
      await submit(op, convert(row), target: target);
    } catch (e) {
      if (mounted) setState(() => message = error(e));
    }
  }

  List<FinanceRow> get students => financeRows(board?['students']);
  List<FinanceRow> get schedules => financeRows(board?['schedules']);
  List<FinanceRow> get sponsors => financeRows(board?['sponsors']);
  FinanceRow get recovery => financeRow(board?['recovery'] ?? {});
  FinanceRow? get opened => board?['open_cash_session'] == null
      ? null
      : financeRow(board!['open_cash_session']);
  String money(FinanceRow r, String key) =>
      financeAmount(r[key] as int? ?? 0, r['currency'] as String);
  Widget action(IconData icon, String text, VoidCallback fn) =>
      FilledButton.tonalIcon(
        onPressed: busy ? null : fn,
        icon: Icon(icon),
        label: Text(text),
      );
  Widget panel(String title, IconData icon, List<Widget> children) => Card(
    child: Padding(
      padding: const EdgeInsets.all(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, color: Theme.of(context).colorScheme.primary),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  title,
                  style: Theme.of(context).textTheme.titleLarge,
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          ...children,
        ],
      ),
    ),
  );
  Widget metric(String label, String value, IconData icon) => SizedBox(
    // Two by two on a phone.
    width: MediaQuery.sizeOf(context).width < 480
        ? (MediaQuery.sizeOf(context).width - 36 - 8) / 2
        : 210,
    child: Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icon),
            const SizedBox(height: 8),
            Text(label),
            Text(value, style: Theme.of(context).textTheme.titleLarge),
          ],
        ),
      ),
    ),
  );
  List<Widget> summary() {
    final totals = <String, int>{};
    final overdue = <String, int>{};
    for (final raw in recovery.values) {
      for (final e in financeRow(raw).entries) {
        final r = financeRow(e.value);
        totals[e.key] = (totals[e.key] ?? 0) + (r['remaining_minor'] as int);
        overdue[e.key] = (overdue[e.key] ?? 0) + (r['overdue_minor'] as int);
      }
    }
    return [
      metric('Étudiants', students.length.toString(), Icons.groups_outlined),
      for (final e in totals.entries)
        metric(
          'Créances · ${e.key}',
          financeAmount(e.value, e.key),
          Icons.request_quote_outlined,
        ),
      for (final e in overdue.entries)
        metric(
          'Échues · ${e.key}',
          financeAmount(e.value, e.key),
          Icons.warning_amber_rounded,
        ),
      metric(
        'Ma caisse',
        opened == null ? 'Fermée' : 'Ouverte · ${opened!['currency']}',
        Icons.point_of_sale_outlined,
      ),
    ];
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        leading: backToWorkspace(context, widget.institutionId),
        title: const Text('Finances universitaires'),
        actions: [
          IconButton(
            tooltip: 'Actualiser les finances',
            onPressed: busy ? null : () => reload(),
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: SafeArea(
        child: !current
            ? Center(
                child: Padding(
                  padding: const EdgeInsets.all(24),
                  child: busy
                      ? const CircularProgressIndicator()
                      : Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(message ?? 'Accès à vérifier.'),
                            action(Icons.refresh, 'Réessayer', () => reload()),
                          ],
                        ),
                ),
              )
            : ListView(
                padding: const EdgeInsets.all(18),
                children: [
                  Container(
                    padding: const EdgeInsets.all(22),
                    decoration: BoxDecoration(
                      color: Theme.of(context).colorScheme.primaryContainer,
                      borderRadius: BorderRadius.circular(22),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(workspace!.institutionName),
                        Text(
                          student
                              ? 'Mon compte étudiant'
                              : 'Pilotage financier',
                          style: Theme.of(context).textTheme.headlineMedium,
                        ),
                      ],
                    ),
                  ),
                  if (message != null)
                    Card(
                      child: ListTile(
                        leading: const Icon(Icons.info_outline),
                        title: Text(message!),
                      ),
                    ),
                  if (busy) const LinearProgressIndicator(),
                  if (!student) ...[
                    const SizedBox(height: 12),
                    Wrap(spacing: 8, runSpacing: 8, children: summary()),
                    const SizedBox(height: 10),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        for (final (i, label, icon) in [
                          (0, 'Recouvrement', Icons.people_outline),
                          (1, 'Barèmes', Icons.list_alt),
                          (2, 'Caisse', Icons.point_of_sale_outlined),
                          (3, 'Aides', Icons.handshake_outlined),
                          if (FinancePolicy.reconciliationIn(workspace!))
                            (4, 'Mobile Money', Icons.phone_android),
                        ])
                          ChoiceChip(
                            label: Text(label),
                            avatar: Icon(icon, size: 18),
                            showCheckmark: false,
                            selected: section == i,
                            onSelected: (_) => setState(() => section = i),
                          ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    if (section == 0)
                      LayoutBuilder(
                        builder: (_, c) => c.maxWidth >= 1100 && detail != null
                            ? Row(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Expanded(child: roster()),
                                  Expanded(flex: 2, child: statement()),
                                ],
                              )
                            : Column(
                                children: [
                                  roster(),
                                  if (detail != null) statement(),
                                ],
                              ),
                      ),
                    if (section == 1) fees(),
                    if (section == 2) cashBoard(),
                    if (section == 3) aid(),
                    if (section == 4) mobile(),
                  ] else if (detail != null)
                    statement(),
                ],
              ),
      ),
    );
  }

  Widget roster() => panel('Recouvrement par étudiant', Icons.groups_outlined, [
    TextField(
      decoration: const InputDecoration(
        labelText: 'Nom ou matricule',
        prefixIcon: Icon(Icons.search),
      ),
      onChanged: (v) => setState(() => search = v.toLowerCase()),
    ),
    if (students.isEmpty) const Text('Aucun dossier étudiant enregistré.'),
    for (final s in students.where(
      (s) => '${s['family_name']} ${s['given_names']} ${s['matricule']}'
          .toLowerCase()
          .contains(search),
    ))
      ListTile(
        selected: s['id'] == selectedStudent,
        leading: const CircleAvatar(child: Icon(Icons.person_outline)),
        title: Text('${s['family_name']} ${s['given_names']}'),
        subtitle: Text(
          '${s['matricule']} · ${financeRow(recovery[s['id']] ?? {}).entries.map((e) => financeAmount(financeRow(e.value)['remaining_minor'] as int, e.key)).join(' / ')}',
        ),
        trailing: const Icon(Icons.chevron_right),
        onTap: () {
          selectedStudent = s['id'] as String;
          reload();
        },
      ),
  ]);
  Widget fees() => panel('Barèmes de frais', Icons.list_alt, [
    if (can('finance.schedules', manage))
      action(
        Icons.add,
        'Nouveau barème',
        () => edit('Nouveau barème', FinanceCommand.schedule, [
          field('name', 'Intitulé'),
          field(
            'program_unit_id',
            'Programme',
            options: choices(
              units.where((x) => x['kind'] == 'program').toList(),
              'name',
            ),
          ),
          field(
            'academic_year_id',
            'Année académique',
            options: choices(
              periods.where((x) => x['kind'] == 'academic_year').toList(),
              'name',
            ),
          ),
          field('currency', 'Devise', options: _currencies),
        ], (r) => r),
      ),
    for (final s in schedules)
      ListTile(
        title: Text(s['name'].toString()),
        subtitle: Text('${financeState(s['state'])} · ${s['currency']}'),
        trailing: const Icon(Icons.chevron_right),
        onTap: () {
          selectedSchedule = s['id'] as String;
          reload();
        },
      ),
    if (schedule != null) ...[
      const Divider(),
      Text(
        financeRow(schedule!['schedule'])['name'].toString(),
        style: Theme.of(context).textTheme.titleMedium,
      ),
      for (final x in financeRows(schedule!['items']))
        ListTile(
          title: Text(x['label'].toString()),
          subtitle: Text('${x['code']} · Échéance ${financeDate(x['due_on'])}'),
          trailing: Text(
            financeAmount(
              x['amount_minor'] as int,
              financeRow(schedule!['schedule'])['currency'] as String,
            ),
          ),
        ),
      if ((can('finance.schedules', manage) ||
              can('finance.schedules_publish', manage)) && financeRow(schedule!['schedule'])['state'] == 'draft')
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            if (can('finance.schedules', manage))
              action(
              Icons.add,
              'Ajouter un frais',
              () => edit(
                'Ajouter un frais',
                FinanceCommand.fee,
                [
                  field('code', 'Code'),
                  field('label', 'Libellé'),
                  field('amount', 'Montant'),
                  field('due_on', 'Échéance AAAA-MM-JJ', optional: true),
                  field('installment_no', 'Tranche', initial: '1'),
                ],
                (r) => {
                  'code': r['code'],
                  'label': r['label'],
                  'amount_minor': financeMinor(r['amount'] as String),
                  'due_on': r['due_on'],
                  'installment_no': int.parse(r['installment_no'] as String),
                },
                target: selectedSchedule,
              ),
            ),
            if (can('finance.schedules_publish', manage))
              action(
              Icons.check_circle_outline,
              'Publier le barème',
              () => edit(
                'Confirmer la publication',
                FinanceCommand.publish,
                [],
                (r) => r,
                target: selectedSchedule,
              ),
            ),
          ],
        ),
    ],
  ]);
  Widget
  cashBoard() => panel('Sessions de caisse', Icons.point_of_sale_outlined, [
    if (can('finance.cash_open', cash) && opened == null)
      action(
        Icons.lock_open,
        'Ouvrir ma caisse',
        () => edit(
          'Ouvrir ma caisse',
          FinanceCommand.openCash,
          [
            field('currency', 'Devise', options: _currencies),
            field('amount', 'Fond d’ouverture', initial: '0'),
          ],
          (r) => {
            'currency': r['currency'],
            'opening_float_minor': financeMinor(r['amount'] as String),
          },
        ),
      ),
    if (can('finance.cash_close', cash) && opened != null) ...[
      Text(
        'Caisse ouverte · ${opened!['currency']} · fond ${money(opened!, 'opening_float_minor')}',
      ),
      action(
        Icons.lock_outline,
        'Clôturer ma caisse',
        () => edit(
          'Clôturer la caisse',
          FinanceCommand.closeCash,
          [
            field('counted', 'Montant physique compté'),
            field('note', 'Justifier tout écart', optional: true),
          ],
          (r) => {
            'counted_minor': financeMinor(r['counted'] as String),
            'note': r['note'],
          },
        ),
      ),
    ],
    for (final s in financeRows(board?['cash_sessions']))
      ListTile(
        leading: Icon(
          s['state'] == 'open' ? Icons.lock_open : Icons.lock_outline,
        ),
        title: Text('${financeState(s['state'])} · ${s['currency']}'),
        subtitle: Text(
          '${financeDate(s['opened_at'], time: true)}\nFond : ${money(s, 'opening_float_minor')}',
        ),
        trailing: s['variance_minor'] == null
            ? null
            : Text('Écart : ${money(s, 'variance_minor')}'),
      ),
  ]);
  Future<void> assess(FinanceRow st) async {
    final d = detail!;
    final row = await form('Affecter un barème', [
      field(
        'schedule',
        'Barème publié',
        options: choices(
          schedules
              .where(
                (s) =>
                    s['state'] == 'published' &&
                    s['program_unit_id'] == st['program_unit_id'],
              )
              .toList(),
          'name',
        ),
      ),
      field(
        'registration',
        'Inscription',
        options: choices(financeRows(d['registrations']), 'academic_year_id'),
      ),
    ]);
    if (row != null)
      await submit(FinanceCommand.assess, {
        'student_id': st['id'],
        'registration_id': row['registration'],
      }, target: row['schedule'] as String);
  }

  Future<void> receiptPdf(FinanceRow receipt) async {
    if (!current || busy) return;
    final generation = epoch;
    final w = workspace!;
    try {
      final bytes = await read.receiptPdf(iid, receipt['id'] as String);
      final fresh = await ref.read(campusWorkspaceQueryProvider)(iid);
      if (!mounted ||
          generation != epoch ||
          !current ||
          !w.sameAuthorization(fresh))
        return;
      final name = '${receipt['reference']}.pdf';
      await showDialog<void>(
        context: context,
        builder: (dialogContext) {
          receiptDialogContext = dialogContext;
          return Dialog.fullscreen(
            child: Scaffold(
              appBar: AppBar(
                title: Text(name),
                leading: IconButton(
                  icon: const Icon(Icons.close),
                  tooltip: 'Fermer',
                  onPressed: () => Navigator.pop(dialogContext),
                ),
                actions: [
                  IconButton(
                    tooltip: 'Télécharger le PDF',
                    icon: const Icon(Icons.download),
                    onPressed: () async {
                      if (!mounted || generation != epoch || !current) return;
                      try {
                        final authorization = await ref.read(
                          campusWorkspaceQueryProvider,
                        )(iid);
                        if (!mounted ||
                            generation != epoch ||
                            !current ||
                            !w.sameAuthorization(authorization))
                          return;
                        final confirmed = await read.receiptPdf(
                          iid,
                          receipt['id'] as String,
                        );
                        if (!mounted || generation != epoch || !current) return;
                        final saved = await exportReceiptFile(name, confirmed);
                        if (saved && dialogContext.mounted) {
                          ScaffoldMessenger.of(dialogContext).showSnackBar(
                            const SnackBar(content: Text('Export du reçu demandé.')),
                          );
                        }
                      } catch (e) {
                        if (dialogContext.mounted)
                          ScaffoldMessenger.of(dialogContext)
                              .showSnackBar(SnackBar(content: Text(error(e))));
                      }
                    },
                  ),
                ],
              ),
              body: PdfViewer.data(bytes, sourceName: name),
            ),
          );
        },
      );
      receiptDialogContext = null;
    } catch (e) {
      if (mounted && generation == epoch) setState(() => message = error(e));
    }
  }

  Future<void> createPlan(FinanceRow st, FinanceRow d) async {
    final row = await form('Créer un échéancier', [
      field(
        'registration_id',
        'Inscription',
        options: choices(financeRows(d['registrations']), 'academic_year_id'),
      ),
      field('name', 'Intitulé'),
      field('reason', 'Motif'),
      field('first_amount', 'Montant 1'),
      field('first_date', 'Échéance 1 AAAA-MM-JJ'),
      field('second_amount', 'Montant 2', optional: true),
      field('second_date', 'Échéance 2 AAAA-MM-JJ', optional: true),
      field('third_amount', 'Montant 3', optional: true),
      field('third_date', 'Échéance 3 AAAA-MM-JJ', optional: true),
    ]);
    if (row == null) return;
    try {
      final lines = <FinanceRow>[];
      for (final prefix in ['first', 'second', 'third']) {
        final amount = row['${prefix}_amount']?.toString().trim() ?? '';
        final due = row['${prefix}_date']?.toString().trim() ?? '';
        if (amount.isEmpty && due.isEmpty) continue;
        if (amount.isEmpty || due.isEmpty)
          throw const FinanceFailure('refused');
        lines.add({
          'sequence_no': lines.length + 1,
          'amount_minor': financeMinor(amount),
          'due_on': due,
        });
      }
      await submit(FinanceCommand.plan, {
        'student_id': st['id'],
        'registration_id': row['registration_id'],
        'name': row['name'],
        'reason': row['reason'],
        'lines': lines,
      });
    } catch (e) {
      if (mounted) setState(() => message = error(e));
    }
  }

  Widget statement() {
    final d = detail!;
    final st = financeRow(d['student']);
    final balances = financeRow(d['balances_by_currency']);
    return panel(
      'Dossier financier · ${st['family_name']} ${st['given_names']}',
      Icons.receipt_long_outlined,
      [
        Wrap(
          spacing: 8,
          children: [
            for (final e in balances.entries)
              metric(
                'Reste à payer',
                financeAmount(e.value as int, e.key),
                Icons.account_balance_wallet_outlined,
              ),
          ],
        ),
        if (can('finance.assess', manage) ||
            can('finance.plans', manage) ||
            can('finance.credits', manage) ||
            can('finance.sponsors_apply', manage))
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              if (can('finance.assess', manage)) action(
                Icons.assignment_outlined,
                'Affecter un barème',
                () => assess(st),
              ),
              if (can('finance.plans', manage)) action(
                Icons.calendar_month_outlined,
                'Créer un échéancier',
                () => createPlan(st, d),
              ),
              if (can('finance.credits', manage)) action(
                Icons.school_outlined,
                'Bourse ou remise',
                () => edit(
                  'Bourse ou remise',
                  FinanceCommand.credit,
                  [
                    field(
                      'kind',
                      'Type',
                      options: [
                        {'id': 'scholarship', 'name': 'Bourse'},
                        {'id': 'discount', 'name': 'Remise'},
                      ],
                    ),
                    field('currency', 'Devise', options: _currencies),
                    field('amount', 'Montant'),
                    field('reference', 'Référence'),
                    field('note', 'Motif'),
                  ],
                  (r) => {
                    ...r,
                    'student_id': st['id'],
                    'amount_minor': financeMinor(r['amount'] as String),
                  }..remove('amount'),
                ),
              ),
              if (can('finance.sponsors_apply', manage)) action(
                Icons.handshake_outlined,
                'Appliquer une convention',
                () async {
                  final row = await form('Appliquer une convention', [
                    field(
                      'sponsor',
                      'Partenaire',
                      options: choices(sponsors, 'name'),
                    ),
                    field('amount', 'Montant'),
                    field('note', 'Motif'),
                  ]);
                  if (row == null) return;
                  try {
                    await submit(FinanceCommand.applySponsor, {
                      'student_id': st['id'],
                      'amount_minor': financeMinor(row['amount'] as String),
                      'note': row['note'],
                    }, target: row['sponsor'] as String);
                  } catch (e) {
                    if (mounted) setState(() => message = error(e));
                  }
                },
              ),
            ],
          ),
        if (can('finance.collect', cash) && opened != null)
          action(
            Icons.payments_outlined,
            'Encaisser en espèces',
            () => edit(
              'Encaisser en espèces',
              FinanceCommand.payment,
              [
                field('amount', 'Montant en ${opened!['currency']}'),
                field(
                  'external_reference',
                  'Référence unique à conserver',
                  initial: const Uuid().v4(),
                ),
                field('note', 'Note', optional: true),
              ],
              (r) => {
                'student_id': st['id'],
                'amount_minor': financeMinor(r['amount'] as String),
                'currency': opened!['currency'],
                'method': 'cash',
                'external_reference': r['external_reference'],
                'note': r['note'],
              },
            ),
          ),
        const Divider(),
        const Text(
          'Frais et échéances',
          style: TextStyle(fontWeight: FontWeight.bold),
        ),
        for (final x in financeRows(d['charges']))
          ListTile(
            title: Text(x['label'].toString()),
            subtitle: Text(
              '${financeState(x['state'])} · ${x['due_on'] == null ? 'Sans échéance' : financeDate(x['due_on'])}',
            ),
            trailing: Text(
              financeAmount(
                (x['amount_minor'] as int) - (x['paid_minor'] as int),
                x['currency'] as String,
              ),
            ),
          ),
        const Divider(),
        const Text(
          'Vieillissement des créances',
          style: TextStyle(fontWeight: FontWeight.bold),
        ),
        for (final e in financeRow(d['aging_by_currency']).entries)
          Wrap(
            spacing: 12,
            children: [
              for (final a in financeRow(e.value).entries)
                Chip(
                  label: Text(
                    '${financeState(a.key)} : ${financeAmount(a.value as int, e.key)}',
                  ),
                ),
            ],
          ),
        const Divider(),
        const Text(
          'Échéanciers',
          style: TextStyle(fontWeight: FontWeight.bold),
        ),
        for (final entry in financeRows(d['payment_plans']))
          Builder(
            builder: (_) {
              final plan = financeRow(entry['plan']);
              final currency = plan['currency']?.toString();
              return ExpansionTile(
                title: Text(plan['name'].toString()),
                subtitle: Text(currency ?? 'Devise historique à vérifier'),
                children: [
                  for (final line in financeRows(entry['lines']))
                    ListTile(
                      title: Text(
                        'Échéance ${line['sequence_no']} · ${financeDate(line['due_on'])}',
                      ),
                      trailing: Text(
                        currency == null
                            ? 'Devise inconnue'
                            : financeAmount(
                                line['amount_minor'] as int,
                                currency,
                              ),
                      ),
                    ),
                ],
              );
            },
          ),
        const Divider(),
        const Text(
          'Reçus officiels',
          style: TextStyle(fontWeight: FontWeight.bold),
        ),
        for (final r in financeRows(d['receipts']))
          ListTile(
            leading: MediaQuery.sizeOf(context).width < 450
                ? null
                : const Icon(Icons.receipt_outlined),
            title: SelectableText(
              r['reference'].toString(),
              style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
            ),
            subtitle: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  money(r, 'amount_minor'),
                  style: const TextStyle(fontWeight: FontWeight.bold),
                ),
                Text(
                  '${financeDate(r['issued_at'], time: true)} · ${r['reversed'] == true ? 'Annulé' : financeState(r['payment_method'])}',
                ),
              ],
            ),
            trailing: Wrap(
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                IconButton(
                  tooltip: 'Ouvrir le reçu PDF',
                  icon: const Icon(Icons.picture_as_pdf_outlined),
                  onPressed: () => receiptPdf(r),
                ),
                if (can('finance.refund', manage) &&
                    r['reversed'] != true &&
                    r['payment_method'] == 'cash' &&
                    opened != null)
                  IconButton(
                    tooltip: 'Annuler le reçu',
                    icon: const Icon(Icons.undo),
                    onPressed: () => edit(
                      'Annuler le reçu',
                      FinanceCommand.refund,
                      [field('reason', 'Motif de l’annulation')],
                      (r) => r,
                      target: r['id'] as String,
                    ),
                  ),
              ],
            ),
          ),
        const Divider(),
        const Text(
          'Historique comptable',
          style: TextStyle(fontWeight: FontWeight.bold),
        ),
        for (final r in financeRows(d['ledger']))
          ListTile(
            title: Text(financeState(r['kind'])),
            subtitle: Text(
              [
                if (r['note'] != null) r['note'].toString(),
                if (r['kind'] != 'charge') r['reference'].toString(),
              ].join(' · '),
            ),
            trailing: Text(money(r, 'amount_minor')),
          ),
      ],
    );
  }

  Widget aid() =>
      panel('Conventions de prise en charge', Icons.handshake_outlined, [
        if (can('finance.sponsors', manage))
          action(
            Icons.add,
            'Ajouter un partenaire',
            () => edit(
              'Nouvelle convention',
              FinanceCommand.sponsor,
              [
                field('name', 'Nom'),
                field('reference', 'Référence'),
                field('currency', 'Devise', options: _currencies),
                field('amount', 'Plafond'),
                field('valid_from', 'Début AAAA-MM-JJ'),
                field('valid_until', 'Fin AAAA-MM-JJ'),
              ],
              (r) =>
                  {...r, 'ceiling_minor': financeMinor(r['amount'] as String)}
                    ..remove('amount'),
            ),
          ),
        for (final s in sponsors)
          ListTile(
            title: Text(s['name'].toString()),
            subtitle: Text('${s['reference']} · ${s['valid_until']}'),
            trailing: Text(
              financeAmount(
                (s['ceiling_minor'] as int) - (s['used_minor'] as int),
                s['currency'] as String,
              ),
            ),
          ),
        const Text(
          'Sélectionnez un étudiant dans Recouvrement pour attribuer une aide.',
        ),
      ]);
  Widget mobile() => panel('Rapprochement Mobile Money', Icons.phone_android, [
    const Text(
      'Un rapprochement est une preuve documentaire, jamais un encaissement. Seule une confirmation fournisseur authentifiée crée un reçu. Aucun prestataire réel activé ici.',
    ),
    if (operations.isEmpty) const Text('Aucune opération à rapprocher.'),
    for (final row in operations)
      Builder(
        builder: (_) {
          final i = financeRow(row['intent']);
          return Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '${i['merchant_reference']} · ${i['provider']}',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  Text(
                    '${financeState(i['status'])} · ${money(i, 'amount_minor')}',
                  ),
                  for (final r in financeRows(row['reconciliations']))
                    ListTile(
                      title: Text(
                        r['matched'] == true
                            ? 'Concordant'
                            : 'Écart à examiner',
                      ),
                      subtitle: Text(
                        '${financeState(r['provider_status'])} / ${financeState(r['local_status'])}',
                      ),
                    ),
                  if (can('finance.online_reconcile', manage) ||
                      can('finance.online_cancel', manage))
                    Wrap(
                      spacing: 8,
                      runSpacing: 6,
                      children: [
                        if (can('finance.online_reconcile', manage)) action(
                          Icons.fact_check_outlined,
                          'Consigner une observation',
                          () => edit(
                            'Observation documentaire',
                            FinanceCommand.observe,
                            [
                              field(
                                'provider_status',
                                'Statut observé',
                                options: [
                                  for (final status in [
                                    'pending',
                                    'succeeded',
                                    'failed',
                                    'expired',
                                    'cancelled',
                                    'not_found',
                                  ])
                                    {
                                      'id': status,
                                      'name': financeState(status),
                                    },
                                ],
                              ),
                              field(
                                'provider_reference',
                                'Référence fournisseur',
                                optional: true,
                              ),
                              field('detail', 'Détail', optional: true),
                            ],
                            (r) => r,
                            target: i['id'] as String,
                          ),
                        ),
                        if (i['status'] == 'pending' &&
                            can('finance.online_cancel', manage))
                          action(
                            Icons.cancel_outlined,
                            'Annuler la demande',
                            () => edit(
                              'Annulation de la demande (ne rembourse pas un paiement)',
                              FinanceCommand.cancel,
                              [field('reason', 'Motif')],
                              (r) => r,
                              target: i['id'] as String,
                            ),
                          ),
                      ],
                    ),
                  for (final attempt in financeRows(row['attempts']))
                    ListTile(
                      leading: const Icon(Icons.history),
                      title: Text(
                        '${attempt['kind']} · ${financeState(attempt['outcome'])}',
                      ),
                      subtitle: Text(attempt['detail']?.toString() ?? ''),
                    ),
                  if (can('finance.online_reconcile', manage))
                    action(
                      Icons.compare_arrows,
                      'Rapprocher',
                      () => edit(
                        'Rapprochement documentaire',
                        FinanceCommand.reconcile,
                        [
                          field(
                            'provider_status',
                            'Statut observé',
                            options: [
                              for (final s in [
                                'pending',
                                'succeeded',
                                'failed',
                                'expired',
                                'cancelled',
                                'not_found',
                              ])
                                {'id': s, 'name': financeState(s)},
                            ],
                          ),
                          field(
                            'provider_reference',
                            'Référence fournisseur',
                            optional: true,
                          ),
                          field('note', 'Justification', optional: true),
                        ],
                        (r) => r,
                        target: i['id'] as String,
                      ),
                    ),
                ],
              ),
            ),
          );
        },
      ),
  ]);
}

class _FinanceDialog extends StatefulWidget {
  const _FinanceDialog(this.title, this.fields);
  final String title;
  final List<_Field> fields;
  @override
  State<_FinanceDialog> createState() => _FinanceDialogState();
}

class _FinanceDialogState extends State<_FinanceDialog> {
  final _key = GlobalKey<FormState>();
  final FinanceRow _values = {};
  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(widget.title),
    content: SizedBox(
      width: 460,
      child: SingleChildScrollView(
        child: Form(
          key: _key,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              for (final f in widget.fields)
                Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: f.options == null
                      ? TextFormField(
                          initialValue: f.initial,
                          decoration: InputDecoration(labelText: f.label),
                          validator: (v) =>
                              !f.optional && (v ?? '').trim().isEmpty
                              ? 'Champ requis'
                              : null,
                          onSaved: (v) {
                            if ((v ?? '').trim().isNotEmpty)
                              _values[f.key] = v!.trim();
                          },
                        )
                      : DropdownButtonFormField<String>(
                          isExpanded: true,
                          decoration: InputDecoration(labelText: f.label),
                          items: [
                            for (final x in f.options!)
                              DropdownMenuItem(
                                value: x['id'] as String,
                                child: Text(x['name'].toString()),
                              ),
                          ],
                          onChanged: (_) {},
                          validator: (v) => v == null ? 'Choix requis' : null,
                          onSaved: (v) => _values[f.key] = v,
                        ),
                ),
            ],
          ),
        ),
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Annuler'),
      ),
      FilledButton(
        onPressed: () {
          if (_key.currentState?.validate() == true) {
            _key.currentState!.save();
            Navigator.pop(context, _values);
          }
        },
        child: const Text('Confirmer en ligne'),
      ),
    ],
  );
}
