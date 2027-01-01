import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../admissions/application/admission_ports.dart';
import '../../admissions/application/staff_admission_ports.dart';
import '../../admissions/presentation/admission_providers.dart';
import '../../admissions/presentation/staff_admission_common.dart';
import '../../campus/domain/campus_workspace.dart';
import '../application/next_cycle_ports.dart';
import '../domain/next_cycle.dart';
import '../infrastructure/api_next_cycle.dart';

final _api = Provider<ApiNextCycle>(
    (ref) => ApiNextCycle(ref.watch(admissionTransportProvider)));
final nextCycleQueriesProvider =
    Provider<NextCycleQueries>((ref) => ref.watch(_api));
final nextCycleCommandsProvider =
    Provider<NextCycleCommands>((ref) => ref.watch(_api));

/// Our graduates go on, in the same file and with the same matricule.
class NextCyclePage extends ConsumerStatefulWidget {
  const NextCyclePage({super.key, required this.id});
  final String id;
  @override
  ConsumerState<NextCyclePage> createState() => _NextCycleState();
}

class _NextCycleState extends StaffRemoteState<NextCyclePage, NextCycleBoard> {
  final _chosen = <String>{};
  String? _entrance, _notice, _done;
  String _filter = '';

  @override
  String get institution => widget.id;
  @override
  CampusWorkspaceAction get capability => CampusWorkspaceAction.studentRecords;
  @override
  Future<NextCycleBoard> fetch(StaffAdmissionQueries queries) =>
      ref.read(nextCycleQueriesProvider).board(institution);

  Future<void> _enter(Entrance place, List<Graduate> people) async {
    if (!await confirmAdmission(
            context,
            'Inscrire ${_people(people.length)}',
            '${place.label}\nChacun garde son dossier et son matricule. Un nouveau cycle s’ouvre avec les cours de cette promotion ; les crédits du premier diplôme n’y comptent pas.') ||
        !mounted) {
      return;
    }
    setState(() => _notice = _done = null);
    final result = await perform<EnteredCycle?>((_) async {
      try {
        return await ref
            .read(nextCycleCommandsProvider)
            .enter(institution, place.id, [for (final g in people) g.id]);
      } on AdmissionFailure catch (failure) {
        if (failure.kind == 'forbidden') rethrow;
        _notice = _refusal(failure.kind);
        return null;
      }
    });
    if (!mounted || result == null) return;
    setState(() {
      _chosen.clear();
      _done = [
        '${_people(result.count)} ${result.count == 1 ? 'inscrit' : 'inscrits'}.',
        if (result.held.isNotEmpty)
          'En attente, à cause d’un blocage sur le dossier : ${result.held.join(', ')}.',
      ].join(' ');
    });
  }

  @override
  Widget build(BuildContext context) {
    final board = data;
    final place =
        board?.entrances.where((e) => e.id == _entrance).firstOrNull;
    final shown = [
      for (final g in board?.graduates ?? const <Graduate>[])
        if (g.matches(_filter)) g
    ];
    final people = [
      for (final g in board?.graduates ?? const <Graduate>[])
        if (_chosen.contains(g.id)) g
    ];
    final colors = Theme.of(context).colorScheme;
    return screen(
        'Nouveau cycle',
        Icons.school_outlined,
        'Vos diplômés continuent, par exemple en Master, avec le même dossier et le même matricule.',
        [
          if (_notice != null)
            _message(Icons.info_outline, _notice!, colors.secondaryContainer),
          if (_done != null)
            _message(
                Icons.check_circle_outline, _done!, colors.primaryContainer),
          if (board != null && board.entrances.isEmpty)
            admissionEmpty(
                'Aucune promotion d’entrée',
                'Créez la promotion de première année du nouveau cycle, avec son programme de cours.',
                Icons.groups_outlined)
          else if (board != null)
            Card(
                child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          _title('1. La promotion d’entrée'),
                          DropdownButtonFormField<String>(
                              key: ValueKey('entrance-$_entrance'),
                              initialValue: place?.id,
                              isExpanded: true,
                              decoration:
                                  const InputDecoration(labelText: 'Promotion'),
                              items: [
                                for (final e in board.entrances)
                                  DropdownMenuItem(
                                      value: e.id, child: Text(e.label))
                              ],
                              onChanged: (id) =>
                                  setState(() => _entrance = id)),
                          if (place != null)
                            Padding(
                                padding: const EdgeInsets.only(top: 8),
                                child: Text('Programme : ${place.programme}')),
                        ]))),
          if (board != null && board.graduates.isEmpty)
            admissionEmpty(
                'Aucun diplômé disponible',
                'Les étudiants apparaissent ici une fois leur grade inscrit au registre.',
                Icons.workspace_premium_outlined)
          else if (board != null)
            Card(
                child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          _title('2. Les diplômés qui continuent'),
                          TextField(
                              decoration: const InputDecoration(
                                  labelText: 'Nom, matricule ou diplôme',
                                  prefixIcon: Icon(Icons.search)),
                              onChanged: (v) => setState(() => _filter = v)),
                          const SizedBox(height: 8),
                          for (final g in shown.take(_shown))
                            CheckboxListTile(
                                contentPadding: EdgeInsets.zero,
                                value: _chosen.contains(g.id),
                                title: Text(g.name),
                                subtitle: Text([
                                  g.matricule,
                                  g.title,
                                  if (g.honour != null) g.honour!,
                                ].join(' · ')),
                                onChanged: (v) => setState(() => v == true
                                    ? _chosen.add(g.id)
                                    : _chosen.remove(g.id))),
                          if (shown.isEmpty) const Text('Personne à ce nom.'),
                          if (shown.length > _shown)
                            Text(
                                '… et ${shown.length - _shown} autres : précisez la recherche.'),
                          const SizedBox(height: 16),
                          FilledButton.icon(
                              onPressed: place == null || people.isEmpty
                                  ? null
                                  : () => _enter(place, people),
                              icon: const Icon(Icons.how_to_reg_outlined),
                              label: Text(people.isEmpty
                                  ? 'Inscrire'
                                  : 'Inscrire ${_people(people.length)}')),
                        ]))),
        ]);
  }

  Widget _title(String text) => Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Text(text,
          style: Theme.of(context)
              .textTheme
              .titleMedium
              ?.copyWith(fontWeight: FontWeight.w800)));

  Widget _message(IconData icon, String text, Color color) => Card(
      color: color, child: ListTile(leading: Icon(icon), title: Text(text)));

  static const _shown = 50;
}

String _people(int n) => n == 1 ? '1 étudiant' : '$n étudiants';

String _refusal(String kind) => switch (kind) {
      'network' =>
        'Connexion indisponible. Actualisez avant de recommencer : personne n’est inscrit deux fois.',
      'conflict' ||
      'student_graduate_required' =>
        'Un dossier a changé entre-temps. Choisissez à nouveau.',
      'student_year_already_registered' =>
        'Un des étudiants est déjà inscrit dans cette année académique. Choisissez une promotion de l’année suivante.',
      'student_academic_year_must_progress' =>
        'Cette promotion est dans une année déjà passée pour un des étudiants.',
      _ => 'Opération refusée. Vérifiez les choix.',
    };
