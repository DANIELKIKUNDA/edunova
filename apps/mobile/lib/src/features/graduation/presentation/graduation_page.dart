import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../shared/files/export_file.dart';
import '../../admissions/application/admission_ports.dart';
import '../../admissions/application/staff_admission_ports.dart';
import '../../admissions/presentation/staff_admission_common.dart';
import '../../campus/domain/campus_workspace.dart';
import '../domain/graduation.dart';
import 'my_degrees.dart';

/// Every year is checked, the degree enters the register, the diploma follows.
class GraduationPage extends ConsumerStatefulWidget {
  const GraduationPage({super.key, required this.id});
  final String id;
  @override
  ConsumerState<GraduationPage> createState() => _GraduationState();
}

class _GraduationState
    extends StaffRemoteState<GraduationPage, GraduationBoard> {
  final _title = TextEditingController(), _credits = TextEditingController();
  String? _cohort, _notice, _done;
  DegreeGrade _grade = DegreeGrade.bachelor;
  bool _whole = false;
  DateTime _on = DateTime.now();
  CheckedGraduates? _checked;

  @override
  String get institution => widget.id;
  @override
  CampusWorkspaceAction get capability => CampusWorkspaceAction.graduation;
  @override
  Future<GraduationBoard> fetch(StaffAdmissionQueries queries) =>
      ref.read(graduationQueriesProvider).board(institution);

  @override
  void dispose() {
    _title.dispose();
    _credits.dispose();
    super.dispose();
  }

  /// A refusal explains itself beside the choices, which stay there.
  Future<T?> _ask<T>(Future<T> Function() work) async {
    setState(() => _notice = _done = null);
    return perform<T?>((_) async {
      try {
        return await work();
      } on AdmissionFailure catch (failure) {
        if (failure.kind == 'forbidden') rethrow;
        _notice = _refusal(failure.kind);
        if (failure.kind == 'conflict') _checked = null;
        return null;
      }
    });
  }

  void _propose(GraduationBoard board, EndingCohort? cohort,
      {bool keepTitle = true}) {
    _checked = null;
    if (cohort == null) return;
    _title.text = (keepTitle ? cohort.lastTitle : null) ??
        _grade.titleFor(cohort.programme);
    _credits.text = (board.usualCredits[_grade] ?? 0).toStringAsFixed(0);
  }

  DegreeTerms? _terms() {
    final credits =
        double.tryParse(_credits.text.trim().replaceAll(',', '.')) ?? 0;
    if (_cohort == null || _title.text.trim().length < 3 || credits <= 0) {
      setState(() =>
          _notice = 'Écrivez le titre du diplôme et les crédits demandés.');
      return null;
    }
    return DegreeTerms(
        cohort: _cohort!,
        grade: _grade,
        title: _title.text.trim(),
        credits: credits,
        wholeProgramme: _whole,
        on: _on);
  }

  Future<void> _check() async {
    final terms = _terms();
    if (terms == null) return;
    final checked = await _ask(
        () => ref.read(graduationQueriesProvider).check(institution, terms));
    if (mounted && checked != null) setState(() => _checked = checked);
  }

  Future<void> _confer(CheckedGraduates list) async {
    final terms = _terms();
    if (terms == null ||
        !await confirmAdmission(
            context,
            'Conférer le grade à ${_people(list.ready.length)}',
            '« ${terms.title} », inscrit au registre le ${_day(_on)}. '
                'Leur dossier passera à « Diplômé » et leur dernière année sera clôturée.') ||
        !mounted) {
      return;
    }
    final count = await _ask(() => ref
        .read(graduationCommandsProvider)
        .confer(institution, terms, list.agreed));
    if (!mounted || count == null) return;
    setState(() {
      _checked = null;
      _done =
          '${_people(count)} ${count == 1 ? 'inscrit' : 'inscrits'} au registre. Préparez maintenant les diplômes.';
    });
  }

  Future<void> _recognise(List<GraduateLine> lines) async {
    final asked = await showDialog<(double, String)>(
        context: context, builder: (_) => _CreditsDialog(lines.length));
    if (asked == null || !mounted) return;
    final saved = await _ask(() async {
      await ref.read(graduationCommandsProvider).recognise(institution,
          _cohort!, [for (final l in lines) l.id], asked.$1, asked.$2);
      return true;
    });
    if (mounted && saved == true) await _check();
  }

  Future<void> _prepare(List<Degree> degrees) async {
    final result = await _ask(() => ref
        .read(graduationCommandsProvider)
        .prepareDiplomas(institution, [for (final d in degrees) d.id]));
    if (!mounted || result == null) return;
    final (ready, held) = result;
    setState(() => _done = [
          '$ready ${ready == 1 ? 'diplôme prêt' : 'diplômes prêts'}.',
          if (held > 0)
            '${_people(held)} en attente : un blocage est placé sur leur dossier.',
        ].join(' '));
  }

  Future<void> _save(Future<Uint8List> Function() read) async {
    final bytes = await _ask(read);
    if (!mounted || bytes == null) return;
    try {
      if (await exportFile('diplomes.pdf', bytes) && mounted) {
        setState(() => _done = 'Fichier prêt à imprimer, signer et sceller.');
      }
    } catch (_) {
      if (mounted) {
        setState(() => _notice =
            'Le fichier n’a pas pu être enregistré. Réessayez.');
      }
    }
  }

  Future<void> _withdraw(Degree degree) async {
    final reason = await askAdmissionReason(
        context, 'Retirer le grade de ${degree.name} et annuler son diplôme');
    if (reason == null || !mounted) return;
    final gone = await _ask(() async {
      await ref
          .read(graduationCommandsProvider)
          .withdraw(institution, degree.id, reason);
      return true;
    });
    if (mounted && gone == true) {
      setState(() => _done =
          'Grade retiré. La ligne reste au registre avec son motif, et le dossier est rouvert.');
    }
  }

  @override
  Widget build(BuildContext context) {
    final board = data, checked = _checked;
    final cohort = board?.cohorts.where((c) => c.id == _cohort).firstOrNull;
    return screen(
        'Fin de cycle et diplômes',
        Icons.workspace_premium_outlined,
        'Toutes les années sont contrôlées, pas seulement la dernière. Vous voyez le résultat avant d’enregistrer.',
        [
          if (_notice != null)
            _message(Icons.info_outline, _notice!,
                Theme.of(context).colorScheme.secondaryContainer),
          if (_done != null)
            _message(Icons.check_circle_outline, _done!,
                Theme.of(context).colorScheme.primaryContainer),
          if (board != null) ...[
            _step('1. La promotion qui termine', [
              if (board.cohorts.isEmpty)
                const Text('Aucune promotion de dernière année pour le moment.')
              else
                DropdownButtonFormField<String>(
                    key: ValueKey('cohort-$_cohort'),
                    initialValue: cohort?.id,
                    isExpanded: true,
                    decoration: const InputDecoration(labelText: 'Promotion'),
                    items: [
                      for (final c in board.cohorts)
                        DropdownMenuItem(value: c.id, child: Text(c.label))
                    ],
                    onChanged: (id) => setState(() {
                          _cohort = id;
                          _done = null;
                          _propose(
                              board,
                              board.cohorts
                                  .where((c) => c.id == id)
                                  .firstOrNull);
                        })),
            ]),
            if (cohort != null) _degree(board, cohort),
            if (checked != null && cohort != null) ..._result(checked),
            ..._register(board),
          ],
        ]);
  }

  Widget _degree(GraduationBoard board, EndingCohort cohort) =>
      _step('2. Le grade', [
        DropdownButtonFormField<DegreeGrade>(
            initialValue: _grade,
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'Niveau'),
            items: [
              for (final g in DegreeGrade.values)
                DropdownMenuItem(value: g, child: Text(g.label))
            ],
            onChanged: (g) => setState(() {
                  _grade = g ?? _grade;
                  _propose(board, cohort, keepTitle: false);
                })),
        const SizedBox(height: 12),
        TextField(
            controller: _title,
            maxLength: 200,
            maxLines: null,
            decoration: const InputDecoration(
                labelText: 'Titre écrit sur le diplôme', counterText: ''),
            onChanged: (_) => _changed()),
        const SizedBox(height: 12),
        TextField(
            controller: _credits,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: const InputDecoration(
                labelText: 'Crédits demandés pour tout le cycle'),
            onChanged: (_) => _changed()),
        const SizedBox(height: 12),
        DropdownButtonFormField<bool>(
            initialValue: _whole,
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'Mention calculée sur'),
            items: const [
              DropdownMenuItem(value: false, child: Text('La dernière année')),
              DropdownMenuItem(value: true, child: Text('Tout le cycle')),
            ],
            onChanged: (v) {
              _whole = v ?? false;
              _changed();
            }),
        const SizedBox(height: 4),
        ListTile(
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.event_outlined),
            title: const Text('Conféré le'),
            subtitle: Text(_day(_on)),
            trailing: const Icon(Icons.edit_calendar_outlined),
            onTap: () async {
              final today = DateTime.now();
              final day = await showDatePicker(
                  context: context,
                  initialDate: _on,
                  firstDate: DateTime(today.year - 10),
                  lastDate: today);
              if (day != null && mounted) {
                _on = day;
                _changed();
              }
            }),
        const SizedBox(height: 8),
        if (_checked == null)
          FilledButton.icon(
              onPressed: _check,
              icon: const Icon(Icons.fact_check_outlined),
              label: const Text('Contrôler tout le cycle')),
      ]);

  void _changed() => setState(() => _checked = null);

  List<Widget> _result(CheckedGraduates list) => [
        _step('3. Le résultat', [
          Text(list.lines.isEmpty
              ? 'Plus aucun étudiant à diplômer dans cette promotion.'
              : 'Rien n’est encore enregistré.'),
          if (list.ready.isNotEmpty && can('graduation.confer')) ...[
            const SizedBox(height: 16),
            FilledButton.icon(
                onPressed: () => _confer(list),
                icon: const Icon(Icons.workspace_premium_outlined),
                label: Text('Conférer à ${_people(list.ready.length)}')),
          ],
          if (list.shortOfCredits.isNotEmpty &&
              can('graduation.credits')) ...[
            const SizedBox(height: 16),
            const Text(
                'Des années faites avant EduNova, ou ailleurs ? Reconnaissez leurs crédits après avoir vu les relevés.'),
            const SizedBox(height: 8),
            OutlinedButton.icon(
                onPressed: () => _chooseWhom(list.shortOfCredits),
                icon: const Icon(Icons.add_task_outlined),
                label: const Text('Reconnaître des crédits')),
          ],
        ]),
        _group(Icons.hourglass_top_rounded, 'Pas encore', list.waiting),
        _group(Icons.verified_outlined, 'Cycle terminé', list.ready),
      ].nonNulls.toList();

  Future<void> _chooseWhom(List<GraduateLine> lines) async {
    final chosen = await showDialog<List<GraduateLine>>(
        context: context, builder: (_) => _WhoDialog(lines));
    if (chosen != null && chosen.isNotEmpty && mounted) {
      await _recognise(chosen);
    }
  }

  Widget? _group(IconData icon, String title, List<GraduateLine> lines) =>
      lines.isEmpty
          ? null
          : Card(
              clipBehavior: Clip.antiAlias,
              child: ExpansionTile(
                  leading: Icon(icon),
                  title: Text('$title (${lines.length})'),
                  initiallyExpanded: lines.length <= 12,
                  children: [
                    for (final line in lines.take(_shown))
                      ListTile(
                          dense: true,
                          title: Text(line.name),
                          subtitle: Text([
                            line.matricule,
                            if (!line.ready)
                              graduateProblem(line)
                            else ...[
                              creditsText(line.credits),
                              if (line.average != null)
                                '${line.average!.toStringAsFixed(2).replaceAll('.', ',')}/20',
                              if (line.honour != null) line.honour!,
                            ],
                            if (line.recognised > 0)
                              'dont ${creditsText(line.recognised)} reconnus',
                          ].join(' · '))),
                    if (lines.length > _shown)
                      Padding(
                          padding: const EdgeInsets.all(12),
                          child: Text(
                              '… et ${lines.length - _shown} autres étudiants.')),
                  ]));

  List<Widget> _register(GraduationBoard board) {
    final waiting = board.withoutDiploma, ready = board.withDiploma;
    return [
      admissionSection(context, 'Registre des diplômés'),
      if (board.register.isEmpty)
        admissionEmpty('Registre vide', 'Les grades conférés apparaîtront ici.',
            Icons.menu_book_outlined),
      if (waiting.isNotEmpty && can('documents.issue'))
        Align(
            alignment: AlignmentDirectional.centerStart,
            child: FilledButton.icon(
                onPressed: () => _prepare(waiting),
                icon: const Icon(Icons.badge_outlined),
                label: Text(waiting.length == 1
                    ? 'Préparer 1 diplôme'
                    : 'Préparer ${waiting.length} diplômes'))),
      if (ready.isNotEmpty && can('documents.view'))
        Align(
            alignment: AlignmentDirectional.centerStart,
            child: FilledButton.tonalIcon(
                onPressed: () => _save(() => ref
                    .read(graduationQueriesProvider)
                    .diplomas(institution, [for (final d in ready) d.id])),
                icon: const Icon(Icons.print_outlined),
                label: Text(ready.length == 1
                    ? 'Imprimer 1 diplôme'
                    : 'Imprimer ${ready.length} diplômes'))),
      for (final d in board.register.take(_shown))
        Card(
            child: ListTile(
                leading: Icon(d.stands
                    ? Icons.workspace_premium_outlined
                    : Icons.block_outlined),
                title: Text('${d.number} · ${d.name}'),
                subtitle: Text([
                  d.title,
                  if (d.honour != null) 'Mention ${d.honour}',
                  'Conféré le ${dayText(d.on)}',
                  if (!d.stands)
                    'Retiré : ${d.reason ?? ''}'
                  else
                    d.diploma == null
                        ? 'Diplôme à préparer'
                        : 'Diplôme prêt',
                ].join('\n')),
                trailing: !d.stands || workspace == null
                    ? null
                    : PopupMenuButton<String>(
                        tooltip: 'Actions',
                        onSelected: (v) => v == 'pdf'
                            ? _save(() => ref
                                .read(graduationQueriesProvider)
                                .diploma(institution, d.diploma!))
                            : _withdraw(d),
                        itemBuilder: (_) => [
                              if (d.diploma != null && can('documents.view'))
                                const PopupMenuItem(
                                    value: 'pdf',
                                    child: Text('Ouvrir le diplôme')),
                              if (can('graduation.withdraw'))
                                const PopupMenuItem(
                                    value: 'withdraw',
                                    child: Text('Retirer le grade')),
                            ]))),
      if (board.register.length > _shown)
        Padding(
            padding: const EdgeInsets.all(12),
            child: Text(
                '… et ${board.register.length - _shown} lignes plus anciennes.')),
    ];
  }

  Widget _message(IconData icon, String text, Color color) => Card(
      color: color, child: ListTile(leading: Icon(icon), title: Text(text)));

  Widget _step(String title, List<Widget> content) => Card(
      child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(title,
                style: Theme.of(context)
                    .textTheme
                    .titleMedium
                    ?.copyWith(fontWeight: FontWeight.w800)),
            const SizedBox(height: 12),
            ...content,
          ])));

  static const _shown = 100;
}

class _WhoDialog extends StatefulWidget {
  const _WhoDialog(this.lines);
  final List<GraduateLine> lines;
  @override
  State<_WhoDialog> createState() => _WhoDialogState();
}

class _WhoDialogState extends State<_WhoDialog> {
  final _chosen = <String>{};
  @override
  Widget build(BuildContext context) {
    final all = _chosen.length == widget.lines.length;
    return AlertDialog(
        title: const Text('Pour quels étudiants ?'),
        content: SizedBox(
            width: 460,
            child: ListView(shrinkWrap: true, children: [
              CheckboxListTile(
                  value: all,
                  title: const Text('Tous'),
                  onChanged: (_) => setState(() => all
                      ? _chosen.clear()
                      : _chosen.addAll(widget.lines.map((l) => l.id)))),
              for (final l in widget.lines)
                CheckboxListTile(
                    value: _chosen.contains(l.id),
                    title: Text(l.name),
                    subtitle: Text(creditsText(l.credits)),
                    onChanged: (v) => setState(() =>
                        v == true ? _chosen.add(l.id) : _chosen.remove(l.id))),
            ])),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context),
              child: const Text('Annuler')),
          FilledButton(
              onPressed: _chosen.isEmpty
                  ? null
                  : () => Navigator.pop(context, [
                        for (final l in widget.lines)
                          if (_chosen.contains(l.id)) l
                      ]),
              child: const Text('Continuer')),
        ]);
  }
}

class _CreditsDialog extends StatefulWidget {
  const _CreditsDialog(this.people);
  final int people;
  @override
  State<_CreditsDialog> createState() => _CreditsDialogState();
}

class _CreditsDialogState extends State<_CreditsDialog> {
  final _form = GlobalKey<FormState>();
  final _credits = TextEditingController(), _reason = TextEditingController();

  @override
  void dispose() {
    _credits.dispose();
    _reason.dispose();
    super.dispose();
  }

  double? get _value =>
      double.tryParse(_credits.text.trim().replaceAll(',', '.'));

  @override
  Widget build(BuildContext context) => AlertDialog(
          title: const Text('Crédits reconnus'),
          content: Form(
              key: _form,
              child: Column(mainAxisSize: MainAxisSize.min, children: [
                Text(widget.people == 1
                    ? 'Ce nombre remplace celui déjà reconnu pour cet étudiant.'
                    : 'Le même nombre pour chacun des ${widget.people} étudiants. Il remplace celui déjà reconnu.'),
                const SizedBox(height: 12),
                TextFormField(
                    controller: _credits,
                    keyboardType:
                        const TextInputType.numberWithOptions(decimal: true),
                    decoration: const InputDecoration(labelText: 'Crédits'),
                    validator: (_) => (_value ?? -1) < 0 || _value! > 600
                        ? 'Entre 0 et 600'
                        : null),
                const SizedBox(height: 12),
                TextFormField(
                    controller: _reason,
                    maxLines: 2,
                    decoration: const InputDecoration(
                        labelText: 'Sur la base de quels relevés ?'),
                    validator: (v) => (v ?? '').trim().length < 3
                        ? 'Champ obligatoire'
                        : null),
              ])),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('Annuler')),
            FilledButton(
                onPressed: () {
                  if (_form.currentState!.validate()) {
                    Navigator.pop(context, (_value!, _reason.text.trim()));
                  }
                },
                child: const Text('Reconnaître')),
          ]);
}

String _people(int n) => n == 1 ? '1 étudiant' : '$n étudiants';
String _day(DateTime d) => dayText(d.toIso8601String());

String _refusal(String kind) => switch (kind) {
      'network' =>
        'Connexion indisponible. Regardez le registre avant de recommencer : personne n’est inscrit deux fois.',
      'conflict' =>
        'Des dossiers ou des décisions ont changé entre-temps. Contrôlez à nouveau.',
      'graduation_nobody' => 'Aucun étudiant n’est prêt.',
      'graduation_credits_invalid' =>
        'Le nombre de crédits doit être entre 1 et 600.',
      'graduation_date_in_future' => 'La date ne peut pas être dans le futur.',
      'graduation_reason_required' => 'Écrivez le motif.',
      _ => 'Opération refusée. Vérifiez les choix.',
    };
