import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../admissions/application/admission_ports.dart';
import '../../admissions/application/staff_admission_ports.dart';
import '../../admissions/presentation/admission_providers.dart';
import '../../admissions/presentation/staff_admission_common.dart';
import '../../campus/domain/campus_workspace.dart';
import '../application/year_move_ports.dart';
import '../domain/year_move.dart';
import '../infrastructure/api_year_moves.dart';

final _api = Provider<ApiYearMoves>(
    (ref) => ApiYearMoves(ref.watch(admissionTransportProvider)));
final yearMoveQueriesProvider =
    Provider<YearMoveQueries>((ref) => ref.watch(_api));
final yearMoveCommandsProvider =
    Provider<YearMoveCommands>((ref) => ref.watch(_api));

/// The jury decides, the office applies to the whole promotion at once.
class YearMovesPage extends ConsumerStatefulWidget {
  const YearMovesPage({super.key, required this.id});
  final String id;
  @override
  ConsumerState<YearMovesPage> createState() => _YearMovesState();
}

class _YearMovesState
    extends StaffRemoteState<YearMovesPage, List<YearCohort>> {
  String? _origin, _upper, _same, _notice;
  CheckedMoves? _checked;
  int? _moved;

  @override
  String get institution => widget.id;
  @override
  CampusWorkspaceAction get capability => CampusWorkspaceAction.studentRecords;
  @override
  Future<List<YearCohort>> fetch(StaffAdmissionQueries queries) =>
      ref.read(yearMoveQueriesProvider).cohorts(institution);

  /// A refusal explains itself beside the choices, which stay there.
  Future<T?> _ask<T>(Future<T> Function() work) async {
    setState(() => _notice = null);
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

  void _choose(List<YearCohort> all, String? id) => setState(() {
        _origin = id;
        _checked = null;
        _moved = null;
        final from = all.where((c) => c.id == id).firstOrNull;
        // The next year is proposed; the office may choose another promotion.
        _upper = from?.destinations(all, repeat: false).firstOrNull?.id;
        _same = from?.destinations(all, repeat: true).firstOrNull?.id;
      });

  Future<void> _check() async {
    final checked = await _ask(() => ref
        .read(yearMoveQueriesProvider)
        .check(institution, _origin!, _upper, _same));
    if (mounted && checked != null) setState(() => _checked = checked);
  }

  Future<void> _apply(CheckedMoves list) async {
    final left = list.waiting.length;
    if (!await confirmAdmission(
            context,
            'Réinscrire ${_people(list.readyCount)}',
            'L’année qui finit sera clôturée et la suivante ouverte, avec les cours de la nouvelle promotion.'
                '${left == 0 ? '' : ' ${_people(left)} en attente ne ${left == 1 ? 'bouge' : 'bougent'} pas.'}') ||
        !mounted) {
      return;
    }
    final moved = await _ask(() => ref
        .read(yearMoveCommandsProvider)
        .apply(institution, _origin!, _upper, _same, list.agreed));
    if (!mounted || moved == null) return;
    setState(() {
      _moved = moved;
      _checked = null;
    });
  }

  @override
  Widget build(BuildContext context) {
    final all = data ?? const <YearCohort>[], checked = _checked;
    final from = all.where((c) => c.id == _origin).firstOrNull;
    return screen(
        'Année suivante',
        Icons.event_repeat_outlined,
        'Toute une promotion avance selon les décisions publiées du jury. Vous voyez le résultat avant d’enregistrer.',
        [
          if (_notice != null)
            Card(
                color: Theme.of(context).colorScheme.secondaryContainer,
                child: ListTile(
                    leading: const Icon(Icons.info_outline),
                    title: Text(_notice!))),
          if (_moved != null)
            Card(
                color: Theme.of(context).colorScheme.primaryContainer,
                child: ListTile(
                    leading: const Icon(Icons.check_circle_outline),
                    title: Text(_moved == 1
                        ? '1 étudiant réinscrit'
                        : '$_moved étudiants réinscrits'),
                    subtitle: const Text(
                        'Leurs cours de la nouvelle année sont prêts.'))),
          _step('1. La promotion qui finit', [
            _menu('Promotion', all, _origin, (id) => _choose(all, id)),
          ]),
          if (from != null)
            _step('2. Où vont les étudiants', [
              _place('Ceux qui passent',
                  from.destinations(all, repeat: false), _upper, (id) {
                _upper = id;
              }),
              const SizedBox(height: 12),
              _place('Ceux qui reprennent l’année',
                  from.destinations(all, repeat: true), _same, (id) {
                _same = id;
              }),
              const SizedBox(height: 16),
              if (checked == null)
                FilledButton.icon(
                    onPressed: _upper == null && _same == null ? null : _check,
                    icon: const Icon(Icons.fact_check_outlined),
                    label: const Text('Voir le résultat')),
            ]),
          if (checked != null) ..._result(checked),
        ]);
  }

  Widget _menu(String label, List<YearCohort> cohorts, String? value,
          ValueChanged<String?> changed) =>
      DropdownButtonFormField<String?>(
          key: ValueKey('$label-$_origin-$value'),
          initialValue: cohorts.any((c) => c.id == value) ? value : null,
          isExpanded: true,
          decoration: InputDecoration(labelText: label),
          items: [
            for (final c in cohorts)
              DropdownMenuItem(value: c.id, child: Text(c.label))
          ],
          onChanged: changed);

  Widget _place(String label, List<YearCohort> cohorts, String? value,
          void Function(String?) keep) =>
      cohorts.isEmpty
          ? ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.info_outline),
              title: Text(label),
              subtitle: const Text(
                  'Aucune promotion prête pour l’année suivante : créez-la avec son programme de cours.'))
          : _menu(
              label,
              cohorts,
              value,
              (id) => setState(() {
                    keep(id);
                    _checked = null;
                  }));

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

  List<Widget> _result(CheckedMoves list) => [
        _step('3. Le résultat', [
          Text(list.lines.isEmpty
              ? 'Plus aucun étudiant à réinscrire dans cette promotion.'
              : 'Rien n’est encore enregistré.'),
          if (list.readyCount > 0) ...[
            const SizedBox(height: 16),
            FilledButton.icon(
                onPressed: () => _apply(list),
                icon: const Icon(Icons.how_to_reg_outlined),
                label: Text('Réinscrire ${_people(list.readyCount)}')),
          ],
        ]),
        _group(Icons.hourglass_top_rounded, 'En attente', list.waiting),
        _group(Icons.trending_up_rounded, 'Passent', list.ready('advance')),
        _group(Icons.pending_actions_outlined, 'Passent avec dettes',
            list.ready('advance_with_debts')),
        _group(Icons.replay_rounded, 'Reprennent l’année',
            list.ready('repeat')),
      ].nonNulls.toList();

  Widget? _group(IconData icon, String title, List<YearMoveLine> lines) =>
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
                            if (line.problem != null)
                              moveProblem(line.problem!)
                            else if (line.destination != null)
                              line.destination!,
                          ].join(' · '))),
                    if (lines.length > _shown)
                      Padding(
                          padding: const EdgeInsets.all(12),
                          child: Text(
                              '… et ${lines.length - _shown} autres étudiants.')),
                  ]));

  static const _shown = 100;
}

String _people(int n) => n == 1 ? '1 étudiant' : '$n étudiants';

String _refusal(String kind) => switch (kind) {
      'network' =>
        'Connexion indisponible. Regardez à nouveau le résultat avant de recommencer : personne n’est réinscrit deux fois.',
      'conflict' =>
        'Des dossiers ou des décisions ont changé entre-temps. Regardez à nouveau le résultat.',
      'year_move_not_later' =>
        'La promotion choisie doit être dans une année qui commence plus tard.',
      'year_move_without_programme' =>
        'La promotion choisie n’a pas encore de programme de cours.',
      'year_move_level_differs' =>
        'Le niveau de la promotion choisie ne convient pas.',
      'year_move_nobody' => 'Aucun étudiant n’est prêt.',
      _ => 'Opération refusée. Vérifiez les promotions choisies.',
    };
