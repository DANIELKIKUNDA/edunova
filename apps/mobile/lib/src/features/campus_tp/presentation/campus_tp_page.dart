import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/di/providers.dart';
import '../infrastructure/campus_tp_gateway.dart';
import 'campus_courses_page.dart';
import 'campus_tp_shared.dart';

/// What the TP page needs: who is looking, and the TP itself.
class _TpView {
  const _TpView({required this.role, required this.offeringId, this.board, this.mine});
  final CampusCourseRole role;
  final String offeringId;
  final Map<String, dynamic>? board;
  final Map<String, dynamic>? mine;
}

/// One TP. The teacher sees the dashboard of hand-ins; the student sees the
/// instructions, hands in the work and later reads the result. Also the target
/// of the notification sent when the TP is published.
class CampusTpPage extends ConsumerStatefulWidget {
  const CampusTpPage({super.key, required this.institutionId, required this.assignmentId, this.offeringId});
  final String institutionId;
  final String assignmentId;
  final String? offeringId;

  @override
  ConsumerState<CampusTpPage> createState() => _CampusTpPageState();
}

class _CampusTpPageState extends ConsumerState<CampusTpPage> {
  late Future<_TpView> _view = _fetch();
  bool _busy = false;

  CampusTpGateway get _gateway => ref.read(campusTpGatewayProvider);

  Future<_TpView> _fetch() async {
    final role = await loadCampusRole(_gateway, widget.institutionId);
    if (role == CampusCourseRole.teacher) {
      final board = await _gateway.board(widget.institutionId, widget.assignmentId);
      return _TpView(role: role, offeringId: asMap(board['assignment'])['offering_id']?.toString() ?? '', board: board);
    }
    if (role != CampusCourseRole.student) throw const FormatException('Réservé à l’enseignant et aux étudiants du cours.');
    final offerings = widget.offeringId != null
        ? [widget.offeringId!]
        : [for (final c in await _gateway.myCourses(widget.institutionId)) c['id'].toString()];
    for (final offeringId in offerings) {
      for (final row in await _gateway.myTps(widget.institutionId, offeringId)) {
        if (asMap(row['assignment'])['id']?.toString() == widget.assignmentId) {
          return _TpView(role: role, offeringId: offeringId, mine: row);
        }
      }
    }
    throw const FormatException('Ce TP n’est pas ou plus ouvert pour vous.');
  }

  Future<void> _refresh() async {
    setState(() => _view = _fetch());
    await _view.then((_) {}, onError: (_) {});
  }

  Future<void> _run(Future<void> Function() action, String done) async {
    setState(() => _busy = true);
    try {
      await action();
      if (!mounted) return;
      showCampusMessage(context, done);
      await _refresh();
    } on Object catch (error) {
      if (mounted) showCampusMessage(context, campusTpError(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<bool> _confirm(String title, String body, String action) async =>
      await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(title),
          content: Text(body),
          actions: [
            TextButton(onPressed: () => Navigator.of(context).pop(false), child: const Text('Annuler')),
            FilledButton(onPressed: () => Navigator.of(context).pop(true), child: Text(action)),
          ],
        ),
      ) ?? false;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Travail pratique')),
      body: Stack(children: [
        FutureBuilder<_TpView>(
          future: _view,
          builder: (context, snap) => CampusAsyncBody<_TpView>(
            value: snap,
            onRefresh: _refresh,
            builder: (view) => view.role == CampusCourseRole.teacher
                ? _teacherView(view.board!)
                : _StudentTpView(
                    institutionId: widget.institutionId,
                    row: view.mine!,
                    onSubmitted: _refresh,
                  ),
          ),
        ),
        if (_busy) const LinearProgressIndicator(),
      ]),
    );
  }

  Widget _teacherView(Map<String, dynamic> board) {
    final tp = asMap(board['assignment']);
    final counts = asMap(board['counts']);
    final students = asMaps(board['students']);
    final state = tp['state']?.toString();
    final version = (tp['row_version'] as num?)?.toInt() ?? 0;
    final id = tp['id'].toString();
    return ListView(padding: const EdgeInsets.all(16), children: [
      Text((tp['title'] ?? 'TP').toString(), style: Theme.of(context).textTheme.titleLarge),
      const SizedBox(height: 4),
      Text('${tpStateLabel(state)} · à rendre le ${campusDate(tp['due_at'])}'),
      const SizedBox(height: 16),
      Wrap(spacing: 8, runSpacing: 8, children: [
        _CountTile(label: 'Déposés', value: counts['handed_in'], total: counts['students']),
        _CountTile(label: 'En retard', value: counts['late']),
        _CountTile(label: 'Pas déposés', value: counts['not_submitted']),
        _CountTile(label: 'Notés', value: counts['graded']),
      ]),
      const SizedBox(height: 16),
      if (state == 'draft') FilledButton.icon(
        onPressed: _busy ? null : () async {
          if (await _confirm('Envoyer ce TP ?', 'Chaque étudiant de la promotion le recevra avec une notification.', 'Envoyer') && mounted) {
            await _run(() => _gateway.publishTp(widget.institutionId, id, version), 'TP envoyé à la promotion.');
          }
        },
        icon: const Icon(Icons.send_rounded),
        label: const Text('Envoyer le TP à la promotion'),
      ),
      if (state == 'published' || state == 'closed') OutlinedButton.icon(
        onPressed: _busy ? null : () async {
          if (await _confirm('Passer à la correction ?', 'Les étudiants ne pourront plus déposer.', 'Fermer les dépôts') && mounted) {
            await _run(() => _gateway.changeTpState(widget.institutionId, id, toState: 'grading', version: version),
                'Dépôts fermés. Vous pouvez corriger.');
          }
        },
        icon: const Icon(Icons.lock_clock_outlined),
        label: const Text('Fermer les dépôts et corriger'),
      ),
      if (state == 'grading') FilledButton.icon(
        onPressed: _busy ? null : () async {
          if (await _confirm('Publier les résultats ?', 'Chaque étudiant qui a déposé verra sa note et sera prévenu.', 'Publier') && mounted) {
            await _run(() => _gateway.publishResults(widget.institutionId, id, version), 'Résultats publiés.');
          }
        },
        icon: const Icon(Icons.campaign_outlined),
        label: const Text('Publier les résultats'),
      ),
      const SizedBox(height: 16),
      Text('Étudiants', style: Theme.of(context).textTheme.titleMedium),
      for (final s in students) ListTile(
        contentPadding: EdgeInsets.zero,
        leading: Icon(Icons.circle, size: 12, color: submissionStatusColor(context, s['status'])),
        title: Text((s['display_name'] ?? '').toString()),
        subtitle: Text([
          submissionStatusLabel(s['status']),
          if (s['submitted_at'] != null) campusDate(s['submitted_at']),
          if (s['final_score'] != null) 'note ${campusScore(s['final_score'])}/${campusScore(tp['max_score'])}'
          else if (s['proposed_score'] != null) 'proposée ${campusScore(s['proposed_score'])}',
        ].join(' · ')),
        trailing: s['submission_id'] == null ? null : const Icon(Icons.chevron_right_rounded),
        onTap: s['submission_id'] == null ? null : () async {
          await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => SubmissionReviewPage(
            institutionId: widget.institutionId, submissionId: s['submission_id'].toString())));
          if (mounted) await _refresh();
        },
      ),
    ]);
  }
}

class _CountTile extends StatelessWidget {
  const _CountTile({required this.label, required this.value, this.total});
  final String label;
  final Object? value;
  final Object? total;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      width: 150,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(total == null ? '${value ?? 0}' : '${value ?? 0} / $total', style: theme.textTheme.headlineSmall),
        Text(label),
      ]),
    );
  }
}

class _StudentTpView extends ConsumerStatefulWidget {
  const _StudentTpView({required this.institutionId, required this.row, required this.onSubmitted});
  final String institutionId;
  final Map<String, dynamic> row;
  final Future<void> Function() onSubmitted;

  @override
  ConsumerState<_StudentTpView> createState() => _StudentTpViewState();
}

class _StudentTpViewState extends ConsumerState<_StudentTpView> {
  final _answer = TextEditingController();
  final _files = <Map<String, dynamic>>[];
  bool _busy = false;

  @override
  void dispose() {
    _answer.dispose();
    super.dispose();
  }

  String get _tpId => asMap(widget.row['assignment'])['id'].toString();

  Future<void> _attach() async {
    final picked = await pickCampusFile();
    if (picked == null || !mounted) return;
    setState(() => _busy = true);
    try {
      final uploaded = await ref.read(campusTpGatewayProvider).uploadAttachment(widget.institutionId, _tpId,
          fileName: picked.name, bytes: Uint8List.fromList(picked.bytes));
      if (mounted) setState(() => _files.add(uploaded));
    } on Object catch (error) {
      if (mounted) showCampusMessage(context, campusTpError(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _submit() async {
    if (_answer.text.trim().isEmpty && _files.isEmpty) {
      showCampusMessage(context, 'Écrivez une réponse ou joignez un fichier.');
      return;
    }
    setState(() => _busy = true);
    try {
      await ref.read(campusTpGatewayProvider).submit(widget.institutionId, _tpId,
          text: _answer.text.trim(), attachmentRefs: [for (final f in _files) f['ref'].toString()]);
      if (!mounted) return;
      showCampusMessage(context, 'TP déposé. Votre enseignant le voit maintenant.');
      _answer.clear();
      setState(() => _files.clear());
      await widget.onSubmitted();
    } on Object catch (error) {
      if (mounted) showCampusMessage(context, campusTpError(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final tp = asMap(widget.row['assignment']);
    final last = asMap(widget.row['my_last_submission']);
    final result = asMap(widget.row['result']);
    final criteria = asMaps(widget.row['criteria']);
    final attempts = (widget.row['my_attempts'] as num?)?.toInt() ?? 0;
    final maxAttempts = (tp['max_attempts'] as num?)?.toInt() ?? 1;
    final canSubmit = widget.row['can_submit'] == true;
    final late = DateTime.tryParse(tp['due_at']?.toString() ?? '')?.isBefore(DateTime.now()) ?? false;
    return ListView(padding: const EdgeInsets.all(16), children: [
      Text((tp['title'] ?? 'TP').toString(), style: theme.textTheme.titleLarge),
      const SizedBox(height: 4),
      Text('À rendre le ${campusDate(tp['due_at'])} · noté sur ${campusScore(tp['max_score'])}'),
      if ((tp['instructions'] ?? '').toString().isNotEmpty) ...[
        const SizedBox(height: 12),
        SelectableText(tp['instructions'].toString()),
      ],
      if (criteria.isNotEmpty) ...[
        const SizedBox(height: 12),
        Text('Barème', style: theme.textTheme.titleSmall),
        for (final c in criteria) Text('• ${c['label']} : ${campusScore(c['max_points'])} pt'),
      ],
      const Divider(height: 32),
      if (result.isNotEmpty) Card(child: ListTile(
        leading: const Icon(Icons.grade_rounded),
        title: Text('Votre note : ${campusScore(result['final_score'])}/${campusScore(result['max_score'])}'),
        subtitle: (result['feedback'] ?? '').toString().isEmpty ? null : Text(result['feedback'].toString()),
      )),
      if (last.isNotEmpty) ListTile(
        contentPadding: EdgeInsets.zero,
        leading: const Icon(Icons.task_alt_rounded),
        title: Text(last['state'] == 'late' ? 'Déposé en retard' : 'Déposé'),
        subtitle: Text('Le ${campusDate(last['submitted_at'])} · dépôt $attempts sur $maxAttempts'),
      ),
      if (canSubmit) ...[
        if (late) Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Text('La date limite est passée : votre dépôt sera marqué en retard.',
              style: TextStyle(color: theme.colorScheme.error)),
        ),
        Text(last.isEmpty ? 'Votre travail' : 'Déposer une nouvelle version', style: theme.textTheme.titleSmall),
        const SizedBox(height: 8),
        TextField(
          controller: _answer,
          minLines: 5,
          maxLines: 20,
          maxLength: 50000,
          decoration: const InputDecoration(
            border: OutlineInputBorder(),
            hintText: 'Écrivez votre réponse ici, ou joignez votre copie en PDF ou en photo.',
          ),
        ),
        for (final f in _files) ListTile(
          contentPadding: EdgeInsets.zero,
          leading: const Icon(Icons.attach_file_rounded),
          title: Text((f['name'] ?? 'Fichier').toString()),
          trailing: IconButton(
            tooltip: 'Retirer',
            icon: const Icon(Icons.close_rounded),
            onPressed: _busy ? null : () => setState(() => _files.remove(f)),
          ),
        ),
        Wrap(spacing: 8, children: [
          OutlinedButton.icon(
            onPressed: _busy ? null : _attach,
            icon: const Icon(Icons.attach_file_rounded),
            label: const Text('Joindre un PDF ou une photo'),
          ),
          FilledButton.icon(
            onPressed: _busy ? null : _submit,
            icon: const Icon(Icons.upload_rounded),
            label: const Text('Déposer le TP'),
          ),
        ]),
        if (_busy) const Padding(padding: EdgeInsets.only(top: 8), child: LinearProgressIndicator()),
      ] else if (last.isEmpty && result.isEmpty)
        const Text('Le dépôt n’est pas ouvert pour ce TP.'),
    ]);
  }
}

/// The teacher reads one copy, asks the AI for a proposed mark if wanted,
/// and validates the final mark. The AI never decides alone.
class SubmissionReviewPage extends ConsumerStatefulWidget {
  const SubmissionReviewPage({super.key, required this.institutionId, required this.submissionId});
  final String institutionId;
  final String submissionId;

  @override
  ConsumerState<SubmissionReviewPage> createState() => _SubmissionReviewPageState();
}

class _SubmissionReviewPageState extends ConsumerState<SubmissionReviewPage> {
  late Future<Map<String, dynamic>> _detail = _fetch();
  final _score = TextEditingController();
  final _feedback = TextEditingController();
  bool _busy = false;
  bool _filled = false;

  Future<Map<String, dynamic>> _fetch() =>
      ref.read(campusTpGatewayProvider).submission(widget.institutionId, widget.submissionId);

  @override
  void dispose() {
    _score.dispose();
    _feedback.dispose();
    super.dispose();
  }

  Future<void> _refresh() async {
    setState(() => _detail = _fetch());
    await _detail.then((_) {}, onError: (_) {});
  }

  void _fill(Map<String, dynamic> grade) {
    final score = grade['final_score'] ?? grade['proposed_score'];
    if (score is num) _score.text = campusScore(score);
    final feedback = (grade['feedback'] ?? '').toString();
    if (feedback.isNotEmpty) _feedback.text = feedback;
  }

  Future<void> _askAi() async {
    setState(() => _busy = true);
    try {
      final grade = await ref.read(campusTpGatewayProvider).aiProposal(widget.institutionId, widget.submissionId);
      if (!mounted) return;
      _fill(grade);
      showCampusMessage(context, 'Proposition de l’IA reçue. Vérifiez-la avant de valider.');
      await _refresh();
    } on Object catch (error) {
      if (mounted) showCampusMessage(context, campusTpError(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _validate(double maxScore) async {
    final score = double.tryParse(_score.text.trim().replaceAll(',', '.'));
    if (score == null || score < 0 || score > maxScore) {
      showCampusMessage(context, 'Entrez une note entre 0 et ${campusScore(maxScore)}.');
      return;
    }
    setState(() => _busy = true);
    try {
      await ref.read(campusTpGatewayProvider).validateGrade(widget.institutionId, widget.submissionId,
          finalScore: score, feedback: _feedback.text.trim().isEmpty ? null : _feedback.text.trim());
      if (!mounted) return;
      showCampusMessage(context, 'Note validée.');
      Navigator.of(context).pop();
    } on Object catch (error) {
      if (mounted) showCampusMessage(context, campusTpError(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Copie')),
      body: FutureBuilder<Map<String, dynamic>>(
        future: _detail,
        builder: (context, snap) => CampusAsyncBody<Map<String, dynamic>>(
          value: snap,
          onRefresh: _refresh,
          builder: (detail) {
            final theme = Theme.of(context);
            final tp = asMap(detail['assignment']);
            final sub = asMap(detail['submission']);
            final grade = asMap(detail['grade']);
            final student = asMap(detail['student']);
            final files = asMaps(detail['attachments']);
            final maxScore = (tp['max_score'] as num?)?.toDouble() ?? 20;
            if (!_filled) {
              _filled = true;
              _fill(grade);
            }
            final text = (sub['text_content'] ?? '').toString();
            return ListView(padding: const EdgeInsets.all(16), children: [
              Text((student['display_name'] ?? '').toString(), style: theme.textTheme.titleLarge),
              Text('${tp['title'] ?? 'TP'} · déposé le ${campusDate(sub['submitted_at'])}'
                  '${sub['state'] == 'late' ? ' (en retard)' : ''}'),
              const Divider(height: 24),
              if (text.isNotEmpty) SelectableText(text),
              for (final f in files) ListTile(
                contentPadding: EdgeInsets.zero,
                leading: const Icon(Icons.description_outlined),
                title: Text((f['name'] ?? 'Fichier').toString()),
                trailing: f['downloadable'] == true ? const Icon(Icons.visibility_outlined) : null,
                onTap: f['downloadable'] != true ? null : () => openCampusFile(context, () => ref
                    .read(campusTpGatewayProvider)
                    .attachment(widget.institutionId, widget.submissionId, (f['index'] as num).toInt())),
              ),
              if (text.isEmpty && files.isEmpty) const Text('Copie vide.'),
              const Divider(height: 24),
              if (grade['proposed_score'] != null) Card(child: ListTile(
                leading: const Icon(Icons.auto_awesome_outlined),
                title: Text('Note proposée : ${campusScore(grade['proposed_score'])}/${campusScore(maxScore)}'
                    '${grade['proposal_source'] == 'ai_assist' ? ' (IA)' : ''}'),
                subtitle: (grade['feedback'] ?? '').toString().isEmpty ? null : Text(grade['feedback'].toString()),
              )),
              if (grade['final_score'] == null) OutlinedButton.icon(
                onPressed: _busy || text.isEmpty ? null : _askAi,
                icon: const Icon(Icons.auto_awesome_rounded),
                label: Text(text.isEmpty ? 'L’IA lit seulement les réponses écrites' : 'Demander une proposition à l’IA'),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _score,
                enabled: grade['final_score'] == null,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: InputDecoration(labelText: 'Note finale sur ${campusScore(maxScore)}'),
              ),
              TextField(
                controller: _feedback,
                enabled: grade['final_score'] == null,
                minLines: 2,
                maxLines: 6,
                decoration: const InputDecoration(labelText: 'Commentaire pour l’étudiant'),
              ),
              const SizedBox(height: 12),
              if (grade['final_score'] == null)
                FilledButton.icon(
                  onPressed: _busy ? null : () => _validate(maxScore),
                  icon: const Icon(Icons.check_rounded),
                  label: const Text('Valider la note'),
                )
              else
                Text('Note validée : ${campusScore(grade['final_score'])}/${campusScore(maxScore)}'),
              if (_busy) const Padding(padding: EdgeInsets.only(top: 8), child: LinearProgressIndicator()),
            ]);
          },
        ),
      ),
    );
  }
}
