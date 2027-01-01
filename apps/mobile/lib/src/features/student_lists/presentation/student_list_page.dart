import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../shared/files/export_file.dart';
import '../../admissions/application/admission_ports.dart';
import '../../admissions/application/staff_admission_ports.dart';
import '../../admissions/domain/staff_admission_models.dart';
import '../../admissions/presentation/staff_admission_common.dart';
import '../../campus/domain/campus_workspace.dart';
import '../domain/student_list.dart';
import 'student_list_providers.dart';

/// Enrol a whole promotion from the list the institution already keeps:
/// choose the file, see what each line would do, then decide.
class StudentListPage extends ConsumerStatefulWidget {
  const StudentListPage({super.key, required this.id});
  final String id;
  @override
  ConsumerState<StudentListPage> createState() => _StudentListState();
}

class _StudentListState
    extends StaffRemoteState<StudentListPage, List<CohortChoice>> {
  String? _cohort, _notice;
  ListFile? _file;
  CheckedList? _checked;
  int? _enrolled;

  @override
  String get institution => widget.id;
  @override
  CampusWorkspaceAction get capability => CampusWorkspaceAction.studentRecords;
  @override
  Future<List<CohortChoice>> fetch(StaffAdmissionQueries queries) =>
      queries.cohorts(institution);

  /// A refusal explains itself beside the list; only a lost right closes the page.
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

  Future<void> _pick() async {
    final file = await ref.read(pickListProvider)();
    if (file == null || !mounted) return;
    setState(() {
      _file = file;
      _checked = null;
      _enrolled = null;
      _notice = null;
    });
  }

  Future<void> _check() async {
    final checked = await _ask(() => ref
        .read(studentListQueriesProvider)
        .check(institution, _file!, _cohort));
    if (mounted && checked != null) setState(() => _checked = checked);
  }

  Future<void> _enrol(CheckedList list) async {
    final count = list.news.length;
    if (!await confirmAdmission(
            context,
            'Inscrire ${_people(count)}',
            list.wrong.isEmpty
                ? 'Chacun reçoit un dossier, un matricule et les cours de sa promotion.'
                : '${_lines(list.wrong.length)}') ||
        !mounted) {
      return;
    }
    final done = await _ask(() => ref.read(studentListCommandsProvider).enrol(
        institution, _file!, _cohort, list.agreed, list.wrong.isNotEmpty));
    if (!mounted || done == null) return;
    setState(() {
      _enrolled = done.count;
      _checked = null;
      _file = null;
      if (done.cohorts.length == 1) _cohort = done.cohorts.single;
    });
  }

  Future<void> _save(
      String name, String done, Future<Uint8List> Function() read) async {
    final bytes = await _ask(read);
    if (!mounted || bytes == null) return;
    String? notice;
    try {
      if (await exportFile(name, bytes)) notice = done;
    } catch (_) {
      notice = 'Le fichier n’a pas pu être enregistré. Réessayez.';
    }
    if (mounted) setState(() => _notice = notice);
  }

  Future<void> _slips() async {
    if (!await confirmAdmission(
            context,
            'Préparer les codes',
            'Un petit papier par étudiant qui n’a pas encore activé son compte. '
                'Les codes déjà remis et pas encore utilisés ne marcheront plus.') ||
        !mounted) {
      return;
    }
    await _save(
        'codes-acces.pdf',
        'Codes prêts. Imprimez, découpez et remettez à chacun le sien.',
        () => ref
            .read(studentListCommandsProvider)
            .accessSlips(institution, _cohort!));
  }

  @override
  Widget build(BuildContext context) {
    final cohorts = data ?? const <CohortChoice>[], checked = _checked;
    return screen(
        'Importer une liste',
        Icons.upload_file_outlined,
        'Votre liste Excel suffit. Vous voyez le résultat avant d’inscrire qui que ce soit.',
        [
          if (_notice != null)
            Card(
                color: Theme.of(context).colorScheme.secondaryContainer,
                child: ListTile(
                    leading: const Icon(Icons.info_outline),
                    title: Text(_notice!))),
          if (_enrolled != null)
            Card(
                color: Theme.of(context).colorScheme.primaryContainer,
                child: ListTile(
                    leading: const Icon(Icons.check_circle_outline),
                    title: Text('${_people(_enrolled!)} de plus'),
                    subtitle: const Text(
                        'Leurs dossiers et leurs cours sont prêts. Il reste à leur donner leur code d’accès.'))),
          _step('1. La promotion', [
            DropdownButtonFormField<String?>(
                key: ValueKey('promotion-$_cohort'),
                initialValue:
                    cohorts.any((c) => c.id == _cohort) ? _cohort : null,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Promotion'),
                items: [
                  const DropdownMenuItem(
                      value: null, child: Text('Écrite dans la liste')),
                  for (final cohort in cohorts)
                    DropdownMenuItem(value: cohort.id, child: Text(cohort.label))
                ],
                onChanged: (value) => setState(() {
                      _cohort = value;
                      _checked = null;
                    })),
          ]),
          _step('2. La liste', [
            Text(_file == null
                ? 'Fichier Excel (.xlsx) ou CSV, avec au moins le nom et le prénom.'
                : _file!.name),
            const SizedBox(height: 12),
            Wrap(spacing: 8, runSpacing: 8, children: [
              FilledButton.tonalIcon(
                  onPressed: _pick,
                  icon: const Icon(Icons.folder_open_outlined),
                  label: Text(
                      _file == null ? 'Choisir le fichier' : 'Changer de fichier')),
              if (_file == null)
                OutlinedButton.icon(
                    onPressed: () => _save(
                        'modele-etudiants.xlsx',
                        'Modèle prêt. Remplissez-le, puis revenez ici.',
                        () => ref
                            .read(studentListQueriesProvider)
                            .template(institution)),
                    icon: const Icon(Icons.download_outlined),
                    label: const Text('Télécharger un modèle'))
              else if (checked == null)
                FilledButton.icon(
                    onPressed: _check,
                    icon: const Icon(Icons.fact_check_outlined),
                    label: const Text('Vérifier la liste')),
            ]),
          ]),
          if (checked != null) ..._result(checked),
          if (checked == null)
            _step('Codes d’accès', [
              const Text(
                  'Chaque étudiant active son compte avec un code personnel. EduNova prépare une feuille à imprimer et à découper.'),
              const SizedBox(height: 12),
              OutlinedButton.icon(
                  onPressed: _cohort == null ? null : _slips,
                  icon: const Icon(Icons.print_outlined),
                  label: Text(_cohort == null
                      ? 'Choisissez d’abord la promotion'
                      : 'Préparer les codes')),
            ]),
        ]);
  }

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

  List<Widget> _result(CheckedList list) => [
        _step('3. Le résultat', [
          const Text('Rien n’est encore enregistré.'),
          const SizedBox(height: 12),
          Wrap(spacing: 8, runSpacing: 8, children: [
            _count(Icons.person_add_alt_1_outlined, list.news.length, 'à inscrire'),
            _count(Icons.check_rounded, list.known.length, 'déjà inscrits'),
            _count(Icons.edit_note_outlined, list.wrong.length, 'à corriger'),
          ]),
          if (list.unused.isNotEmpty) ...[
            const SizedBox(height: 12),
            Text('Colonnes non reprises : ${list.unused.join(', ')}.'),
          ],
          if (list.news.isNotEmpty) ...[
            const SizedBox(height: 16),
            FilledButton.icon(
                onPressed: () => _enrol(list),
                icon: const Icon(Icons.how_to_reg_outlined),
                label: Text(list.wrong.isEmpty
                    ? 'Inscrire ${_people(list.news.length)}'
                    : 'Inscrire seulement les lignes correctes (${list.news.length})')),
          ],
        ]),
        if (list.wrong.isNotEmpty) ...[
          _group(Icons.edit_note_outlined, 'À corriger', list.wrong, open: true),
          const Text(
              'Corrigez ces lignes dans votre fichier, puis renvoyez-le entier : les étudiants déjà inscrits ne seront pas inscrits deux fois.'),
        ],
        if (list.news.isNotEmpty)
          _group(Icons.person_add_alt_1_outlined, 'À inscrire', list.news,
              open: list.wrong.isEmpty),
        if (list.known.isNotEmpty)
          _group(Icons.check_rounded, 'Déjà inscrits', list.known),
      ];

  Widget _count(IconData icon, int count, String label) =>
      Chip(avatar: Icon(icon, size: 18), label: Text('$count $label'));

  Widget _group(IconData icon, String title, List<ListLine> lines,
          {bool open = false}) =>
      Card(
          clipBehavior: Clip.antiAlias,
          child: ExpansionTile(
              leading: Icon(icon),
              title: Text('$title (${lines.length})'),
              initiallyExpanded: open,
              children: [
                for (final line in lines.take(_shown))
                  ListTile(
                      dense: true,
                      title: Text(line.name.isEmpty ? 'Sans nom' : line.name),
                      subtitle: Text([
                        'Ligne ${line.number}',
                        if (line.problems.isEmpty) ...[
                          if (line.promotion != null) line.promotion!,
                          if (line.matricule != null) line.matricule!,
                        ] else
                          ...line.problems.map(lineProblem),
                      ].join(' · '))),
                if (lines.length > _shown)
                  Padding(
                      padding: const EdgeInsets.all(12),
                      child: Text('… et ${lines.length - _shown} autres lignes.')),
              ]));

  static const _shown = 100;
}

String _people(int n) => n == 1 ? '1 étudiant' : '$n étudiants';
String _lines(int n) => n == 1
    ? 'La ligne à corriger ne sera pas inscrite.'
    : 'Les $n lignes à corriger ne seront pas inscrites.';

String _refusal(String kind) => switch (kind) {
      'network' =>
        'Connexion indisponible. Vérifiez à nouveau la liste avant de recommencer : rien n’est inscrit deux fois.',
      'conflict' =>
        'Les inscriptions ont changé entre-temps. Vérifiez à nouveau la liste.',
      'student_list_names_missing' =>
        'Aucune colonne « Nom » trouvée. La première ligne du tableau doit porter les titres : Nom, Postnom, Prénom…',
      'student_list_column_twice' =>
        'Deux colonnes portent le même titre. Gardez-en une seule.',
      'student_list_empty' => 'Cette liste est vide.',
      'student_list_too_long' =>
        'Cette liste dépasse 1 000 étudiants. Partagez-la en plusieurs fichiers.',
      'student_list_file_too_big' => 'Ce fichier est trop lourd (5 Mo au plus).',
      'student_list_file_not_supported' =>
        'Ce fichier ne peut pas être lu. Dans Excel, enregistrez-le au format .xlsx, sans mot de passe.',
      'student_list_nobody_new' => 'Tous ces étudiants sont déjà inscrits.',
      'student_access_nobody_waiting' =>
        'Aucun code à préparer : tous les étudiants de cette promotion ont déjà leur compte.',
      _ => 'Opération refusée. Vérifiez la liste et la promotion.',
    };
