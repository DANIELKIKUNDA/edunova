import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../shared/files/export_file.dart';
import '../../../shared/files/pick_list.dart';
import '../../admissions/application/admission_ports.dart';
import '../../admissions/presentation/admission_providers.dart';
import '../../campus/domain/campus_workspace.dart';
import '../application/marks_list_ports.dart';
import '../domain/assessment_models.dart';
import '../domain/marks_list.dart';
import '../infrastructure/api_marks_lists.dart';
import 'secure_board.dart';

final _api = Provider<ApiMarksLists>(
    (ref) => ApiMarksLists(ref.watch(admissionTransportProvider)));
final marksListQueriesProvider =
    Provider<MarksListQueries>((ref) => ref.watch(_api));
final marksListCommandsProvider =
    Provider<MarksListCommands>((ref) => ref.watch(_api));

/// Fill a gradebook from the spreadsheet a teacher already keeps:
/// choose the file, compare it with the gradebook, then decide.
class MarksListPage extends ConsumerStatefulWidget {
  const MarksListPage(
      {super.key, required this.institutionId, required this.offeringId});
  final String institutionId, offeringId;
  @override
  ConsumerState<MarksListPage> createState() => _MarksListState();
}

class _MarksListState extends SecureBoardState<MarksListPage, GradebookBoard> {
  String? _component, _notice;
  ListFile? _file;
  CheckedMarks? _checked;
  int? _recorded;
  bool _working = false;

  @override
  String get institution => widget.institutionId;
  @override
  String get title => 'Importer des cotes';
  @override
  bool allowed(CampusWorkspaceRole role) => pedagogicalStaff(role);
  @override
  Future<GradebookBoard> readBoard(CampusWorkspace w) => ref
      .read(assessmentReadProvider)
      .gradebook(institution, widget.offeringId, student: false);

  /// A refusal explains itself beside the list, which stays there.
  Future<T?> _ask<T>(Future<T> Function(String book) work) async {
    final book = board?.book?.id;
    if (_working || book == null) return null;
    setState(() {
      _working = true;
      _notice = null;
    });
    T? answer;
    String? notice;
    try {
      await checkAuthorization();
      answer = await work(book);
    } on AdmissionFailure catch (failure) {
      notice = _refusal(failure.kind);
      if (failure.kind == 'conflict') _checked = null;
    } catch (error) {
      notice = boardError(error);
    }
    if (!mounted) return null;
    setState(() {
      _working = false;
      _notice = notice;
    });
    return answer;
  }

  Future<void> _pick() async {
    final file = await ref.read(pickListProvider)();
    if (file == null || !mounted) return;
    setState(() {
      _file = file;
      _checked = null;
      _recorded = null;
      _notice = null;
    });
  }

  Future<void> _check() async {
    final checked = await _ask((book) => ref
        .read(marksListQueriesProvider)
        .check(institution, book, _file!, _component));
    if (mounted && checked != null) setState(() => _checked = checked);
  }

  Future<void> _record(CheckedMarks list) async {
    final lowered = list.changed.where((x) => x.lowered).length;
    if (!await confirm([
          'Enregistrer ${_marks(list.news.length + list.changed.length)} dans le carnet ?',
          if (list.changed.isNotEmpty)
            '${_marks(list.changed.length)} déjà dans le carnet ${list.changed.length == 1 ? 'sera remplacée' : 'seront remplacées'}${lowered > 0 ? ', dont $lowered à la baisse' : ''}.',
          if (list.wrong.isNotEmpty)
            'Les lignes à corriger ne seront pas enregistrées.',
        ].join('\n\n')) ||
        !mounted) {
      return;
    }
    final count = await _ask((book) => ref
        .read(marksListCommandsProvider)
        .record(institution, book, _file!, _component, list.agreed,
            list.wrong.isNotEmpty));
    if (!mounted || count == null) return;
    setState(() {
      _recorded = count;
      _checked = null;
      _file = null;
    });
  }

  Future<void> _sheet() async {
    final bytes = await _ask(
        (book) => ref.read(marksListQueriesProvider).sheet(institution, book));
    if (!mounted || bytes == null) return;
    String? notice;
    try {
      if (await exportFile('cotes.xlsx', bytes)) {
        notice = 'Fiche prête. Remplissez-la, puis revenez ici.';
      }
    } catch (_) {
      notice = 'Le fichier n’a pas pu être enregistré. Réessayez.';
    }
    if (mounted) setState(() => _notice = notice);
  }

  @override
  List<Widget> content(GradebookBoard b, CampusWorkspace w) {
    final g = b.book;
    if (!staffFor(w, 'marks.enter') || g == null || g.state != 'open') {
      return [
        card(g?.state == 'locked' || g?.state == 'published'
            ? 'Ce carnet est verrouillé : il ne reçoit plus de cotes.'
            : 'La saisie des cotes n’est pas ouverte pour ce cours.')
      ];
    }
    final checked = _checked, scheme = Theme.of(context).colorScheme;
    return [
      if (_working) const LinearProgressIndicator(),
      if (_notice != null)
        Card(
            color: scheme.secondaryContainer,
            child: ListTile(
                leading: const Icon(Icons.info_outline),
                title: Text(_notice!))),
      if (_recorded != null)
        Card(
            color: scheme.primaryContainer,
            child: ListTile(
                leading: const Icon(Icons.check_circle_outline),
                title: Text(_recorded == 1
                    ? '1 cote enregistrée'
                    : '$_recorded cotes enregistrées'),
                subtitle: const Text(
                    'Les étudiants ne les voient pas avant la publication.'))),
      _step('1. L’évaluation', [
        DropdownButtonFormField<String?>(
            initialValue: _component,
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'Évaluation'),
            items: [
              const DropdownMenuItem(
                  value: null, child: Text('Toutes celles de la liste')),
              for (final c in b.components)
                DropdownMenuItem(
                    value: c.id, child: Text('${c.title} /${_short(c.maximum)}'))
            ],
            onChanged: (value) => setState(() {
                  _component = value;
                  _checked = null;
                })),
      ]),
      _step('2. La liste', [
        Text(_file == null
            ? 'Votre fichier Excel ou CSV, avec le matricule ou le nom, et une colonne par évaluation. Absent : ABS.'
            : _file!.name),
        const SizedBox(height: 12),
        Wrap(spacing: 8, runSpacing: 8, children: [
          FilledButton.tonalIcon(
              onPressed: _working ? null : _pick,
              icon: const Icon(Icons.folder_open_outlined),
              label: Text(
                  _file == null ? 'Choisir le fichier' : 'Changer de fichier')),
          if (_file == null)
            OutlinedButton.icon(
                onPressed: _working ? null : _sheet,
                icon: const Icon(Icons.download_outlined),
                label: const Text('Télécharger la fiche'))
          else if (checked == null)
            FilledButton.icon(
                onPressed: _working ? null : _check,
                icon: const Icon(Icons.fact_check_outlined),
                label: const Text('Vérifier la liste')),
        ]),
      ]),
      if (checked != null) ..._result(checked),
    ];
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

  List<Widget> _result(CheckedMarks list) {
    final writes = list.news.length + list.changed.length;
    return [
      _step('3. Le résultat', [
        const Text('Rien n’est encore enregistré.'),
        const SizedBox(height: 12),
        Wrap(spacing: 8, runSpacing: 8, children: [
          _count(Icons.add_rounded, list.news.length, 'nouvelles'),
          _count(Icons.swap_horiz_rounded, list.changed.length, 'changées'),
          _count(Icons.check_rounded, list.same.length, 'identiques'),
          _count(Icons.edit_note_outlined, list.wrong.length, 'à corriger'),
        ]),
        const SizedBox(height: 12),
        Text('Évaluations lues : ${list.components.join(', ')}.'),
        if (list.unused.isNotEmpty)
          Text('Colonnes non reprises : ${list.unused.join(', ')}.'),
        if (list.withoutMark.isNotEmpty)
          Text(
              'Encore sans cote après cet import : ${list.withoutMark.take(5).join(', ')}${list.withoutMark.length > 5 ? ' et ${list.withoutMark.length - 5} autres' : ''}.'),
        if (writes > 0) ...[
          const SizedBox(height: 16),
          FilledButton.icon(
              onPressed: _working ? null : () => _record(list),
              icon: const Icon(Icons.save_outlined),
              label: Text(list.wrong.isEmpty
                  ? 'Enregistrer ${_marks(writes)}'
                  : 'Enregistrer sans les erreurs ($writes)')),
        ],
      ]),
      if (list.wrong.isNotEmpty)
        _group(Icons.edit_note_outlined, 'À corriger', list.wrong, open: true),
      if (list.changed.isNotEmpty)
        _group(Icons.swap_horiz_rounded, 'Changées', list.changed, open: true),
      if (list.news.isNotEmpty)
        _group(Icons.add_rounded, 'Nouvelles', list.news,
            open: list.wrong.isEmpty && list.changed.isEmpty),
      if (list.same.isNotEmpty)
        _group(Icons.check_rounded, 'Identiques', list.same),
    ];
  }

  Widget _count(IconData icon, int count, String label) =>
      Chip(avatar: Icon(icon, size: 18), label: Text('$count $label'));

  Widget _group(IconData icon, String title, List<MarkEntry> entries,
          {bool open = false}) =>
      Card(
          clipBehavior: Clip.antiAlias,
          child: ExpansionTile(
              leading: Icon(icon),
              title: Text('$title (${entries.length})'),
              initiallyExpanded: open,
              children: [
                for (final x in entries.take(_shown))
                  ListTile(
                      dense: true,
                      title: Text(x.name),
                      subtitle: Text([
                        'Ligne ${x.number}',
                        if (x.component != null) x.component!,
                        if (x.problem != null) markProblem(x.problem!),
                      ].join(' · ')),
                      trailing: x.mark == null
                          ? null
                          : Text(
                              x.before != null && x.before != x.mark
                                  ? '${x.before} → ${x.mark}'
                                  : x.mark!,
                              style: TextStyle(
                                  fontSize: 15,
                                  fontWeight: FontWeight.w700,
                                  color: x.lowered
                                      ? Theme.of(context).colorScheme.error
                                      : null))),
                if (entries.length > _shown)
                  Padding(
                      padding: const EdgeInsets.all(12),
                      child:
                          Text('… et ${entries.length - _shown} autres cotes.')),
              ]));

  static const _shown = 100;
}

String _marks(int n) => n == 1 ? '1 cote' : '$n cotes';
String _short(double n) => n == n.roundToDouble() ? '${n.round()}' : '$n';

String _refusal(String kind) => switch (kind) {
      'network' =>
        'Connexion indisponible. Vérifiez à nouveau la liste avant de recommencer : rien n’est enregistré deux fois.',
      'forbidden' => 'Accès refusé ou autorisation modifiée.',
      'conflict' =>
        'Le carnet a changé entre-temps. Vérifiez à nouveau la liste.',
      'marks_list_students_missing' =>
        'Aucune colonne « Matricule » ou « Nom » trouvée au-dessus des cotes.',
      'marks_list_marks_missing' =>
        'Aucune colonne ne porte le nom d’une évaluation du carnet. Choisissez l’évaluation ci-dessus, ou téléchargez la fiche.',
      'marks_list_scale_differs' =>
        'Une colonne annonce un autre maximum que le carnet (par exemple /10 au lieu de /20). Corrigez la liste.',
      'marks_list_column_twice' =>
        'Deux colonnes parlent de la même chose. Gardez-en une seule.',
      'marks_list_titles_repeat' =>
        'Deux évaluations du carnet ont le même nom. Choisissez l’évaluation ci-dessus.',
      'marks_list_too_long' =>
        'Cette liste dépasse 1 000 étudiants. Partagez-la en plusieurs fichiers.',
      'marks_list_nothing_new' => 'Toutes ces cotes sont déjà dans le carnet.',
      'gradebook_locked' ||
      'gradebook_not_open' =>
        'Le carnet n’est pas ouvert à la saisie.',
      _ => spreadsheetRefusal(kind) ??
          'Opération refusée. Vérifiez la liste et le carnet.',
    };
