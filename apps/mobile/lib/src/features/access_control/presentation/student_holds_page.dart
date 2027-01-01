import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../campus/domain/campus_workspace.dart';
import '../../university_pedagogy/presentation/secure_board.dart';
import '../domain/access_settings.dart';
import '../domain/student_holds.dart';
import 'access_settings_page.dart';

/// What stops one student, with the ways out: lift the hold, or grant a waiver.
class StudentHoldsPage extends ConsumerStatefulWidget {
  const StudentHoldsPage({super.key, required this.id, required this.studentId});
  final String id, studentId;
  @override
  ConsumerState<StudentHoldsPage> createState() => _StudentHoldsState();
}

class _StudentHoldsState
    extends SecureBoardState<StudentHoldsPage, StudentHolds> {
  @override
  String get institution => widget.id;
  @override
  String get title => 'Blocages et dérogations';
  @override
  bool allowedIn(CampusWorkspace workspace) => workspace.may('holds.view');
  @override
  Future<StudentHolds> readBoard(CampusWorkspace workspace) => ref
      .read(studentHoldsReadProvider)
      .studentHolds(institution, widget.studentId);

  @override
  List<Widget> content(StudentHolds board, CampusWorkspace workspace) => [
        const SizedBox(height: 12),
        Wrap(spacing: 8, runSpacing: 8, children: [
          action('Bloquer une démarche', Icons.block_outlined,
              () => _place(board), needs: 'holds.place'),
          action('Accorder une dérogation', Icons.key_outlined,
              () => _waive(board), needs: 'holds.override'),
        ]),
        section('En ce moment', Icons.info_outline),
        if (board.situations.isEmpty) card('Rien ne bloque cet étudiant.'),
        for (final now in board.situations)
          Card(
              child: ListTile(
                  title: Text(now.label),
                  subtitle: Text([
                    if (now.stops.isEmpty)
                      'Rien n’est bloqué.'
                    else
                      'Bloqué :\n${board.labels(now.stops)}',
                    if (now.waived.isNotEmpty)
                      'Permis par dérogation :\n${board.labels(now.waived)}',
                  ].join('\n')))),
        section('Blocages posés par le personnel', Icons.pan_tool_outlined),
        if (board.placed.isEmpty) card('Aucun blocage posé à la main.'),
        for (final hold in board.placed)
          Card(
              child: ListTile(
                  title: Text(hold.reason),
                  subtitle: Text([
                    board.labels(hold.processes),
                    if (hold.releaseNote != null)
                      'Levé : ${hold.releaseNote}'
                    else if (!hold.active)
                      'Terminé'
                    else if (hold.expiresOn != null)
                      'Jusqu’au ${hold.expiresOn}'
                  ].join('\n')),
                  trailing: hold.active && workspace.may('holds.release')
                      ? TextButton(
                          onPressed: busy ? null : () => _release(hold),
                          child: const Text('Lever'))
                      : null)),
        section('Dérogations', Icons.key_outlined),
        if (board.waivers.isEmpty) card('Aucune dérogation.'),
        for (final waiver in board.waivers)
          Card(
              child: ListTile(
                  title: Text(waiver.reason),
                  subtitle: Text([
                    board.labels(waiver.processes),
                    waiver.active
                        ? 'Jusqu’au ${waiver.until}'
                        : 'Terminée le ${waiver.until}'
                  ].join('\n')))),
      ];

  Future<void> _place(StudentHolds board) async {
    final asked = await _form('Bloquer une démarche', board, 'Motif du blocage',
        dateRequired: false);
    if (asked == null) return;
    await perform(() => ref.read(studentHoldsCommandProvider).placeHold(
        institution,
        widget.studentId,
        asked.reason,
        asked.processes,
        asked.date));
  }

  Future<void> _waive(StudentHolds board) async {
    final asked = await _form('Accorder une dérogation', board, 'Motif',
        dateRequired: true);
    if (asked == null) return;
    await perform(() => ref.read(studentHoldsCommandProvider).grantWaiver(
        institution,
        widget.studentId,
        asked.reason,
        asked.processes,
        asked.date!));
  }

  Future<void> _release(StudentHold hold) async {
    final note = await fields('Lever le blocage', ['Motif']);
    if (note == null || note.first.length < 3) return;
    await perform(() => ref.read(studentHoldsCommandProvider).releaseHold(
        institution, widget.studentId, hold.id, note.first));
  }

  Future<_Asked?> _form(String title, StudentHolds board, String label,
          {required bool dateRequired}) =>
      showDialog<_Asked>(
          context: context,
          builder: (_) => _HoldForm(
              title: title,
              label: label,
              processes: board.processes,
              dateRequired: dateRequired));
}

typedef _Asked = ({String reason, Set<String> processes, DateTime? date});

class _HoldForm extends StatefulWidget {
  const _HoldForm(
      {required this.title,
      required this.label,
      required this.processes,
      required this.dateRequired});
  final String title, label;
  final List<AccessChoice> processes;
  final bool dateRequired;
  @override
  State<_HoldForm> createState() => _HoldFormState();
}

class _HoldFormState extends State<_HoldForm> {
  final _reason = TextEditingController();
  final _processes = <String>{};
  DateTime? _date;
  String? _error;

  @override
  void dispose() {
    _reason.dispose();
    super.dispose();
  }

  Future<void> _pickDate() async {
    final today = DateTime.now();
    final date = await showDatePicker(
        context: context,
        initialDate: _date ?? today,
        firstDate: today,
        lastDate: DateTime(today.year + 5));
    if (date != null && mounted) setState(() => _date = date);
  }

  void _submit() {
    final missing = _reason.text.trim().length < 3
        ? 'Écrivez le motif.'
        : _processes.isEmpty
            ? 'Choisissez au moins une démarche.'
            : widget.dateRequired && _date == null
                ? 'Choisissez la date de fin.'
                : null;
    if (missing != null) {
      setState(() => _error = missing);
      return;
    }
    Navigator.pop<_Asked>(context,
        (reason: _reason.text.trim(), processes: _processes, date: _date));
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
          title: Text(widget.title),
          content: SizedBox(
              width: 420,
              child: SingleChildScrollView(
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
                TextField(
                    controller: _reason,
                    maxLength: 300,
                    decoration: InputDecoration(labelText: widget.label)),
                for (final process in widget.processes)
                  CheckboxListTile(
                      contentPadding: EdgeInsets.zero,
                      controlAffinity: ListTileControlAffinity.leading,
                      title: Text(process.label),
                      value: _processes.contains(process.code),
                      onChanged: (ticked) => setState(() => ticked == true
                          ? _processes.add(process.code)
                          : _processes.remove(process.code))),
                TextButton.icon(
                    onPressed: _pickDate,
                    icon: const Icon(Icons.event_outlined),
                    label: Text(_date != null
                        ? 'Jusqu’au ${MaterialLocalizations.of(context).formatMediumDate(_date!)}'
                        : widget.dateRequired
                            ? 'Date de fin'
                            : 'Date de fin (facultative)')),
                if (_error != null)
                  Text(_error!,
                      style: TextStyle(
                          color: Theme.of(context).colorScheme.error)),
              ]))),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('Annuler')),
            FilledButton(onPressed: _submit, child: const Text('Valider'))
          ]);
}
