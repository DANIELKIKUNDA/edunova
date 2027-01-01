import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:qr_flutter/qr_flutter.dart';
import '../../campus/domain/campus_workspace.dart';
import '../domain/assessment_models.dart';
import '../domain/teaching_models.dart';
import 'secure_board.dart';

class AttendancePage extends ConsumerStatefulWidget {
  const AttendancePage(
      {super.key, required this.institutionId, required this.lessonId});
  final String institutionId, lessonId;
  @override
  ConsumerState<AttendancePage> createState() => _AttendancePageState();
}

class _AttendancePageState
    extends SecureBoardState<AttendancePage, AttendanceBoard> {
  @override
  String get institution => widget.institutionId;
  @override
  String get title => 'Présences';
  @override
  Future<AttendanceBoard> readBoard(CampusWorkspace w) =>
      ref.read(attendanceReadProvider).attendance(institution, widget.lessonId);
  String? _code;
  Timer? _timer;
  bool _fetching = false;
  int _codeGeneration = 0;
  @override
  void onClear() {
    _timer?.cancel();
    _timer = null;
    _code = null;
    _codeGeneration++;
  }

  @override
  void dispose() {
    onClear();
    super.dispose();
  }

  Future<void> _refreshCode(AttendanceSessionView s) async {
    if (_fetching || !current) return;
    final gen = _codeGeneration;
    _fetching = true;
    try {
      await checkAuthorization();
      final token =
          await ref.read(attendanceReadProvider).code(institution, s.id);
      if (mounted && current && gen == _codeGeneration) {
        setState(() => _code = token);
      }
    } catch (e) {
      if (mounted && gen == _codeGeneration) {
        onClear();
        await reload(notice: boardError(e));
      }
    } finally {
      _fetching = false;
    }
  }

  Future<void> _showCode(AttendanceSessionView s) async {
    await _refreshCode(s);
    if (mounted && current && _code != null) {
      _timer?.cancel();
      _timer =
          Timer.periodic(const Duration(seconds: 5), (_) => _refreshCode(s));
    }
  }

  @override
  List<Widget> content(AttendanceBoard b, CampusWorkspace w) {
    final staff = staffFor(w, 'attendance.view'), s = b.session;
    final api = ref.read(attendanceCommandProvider);
    return [
      section('Feuille de présence', Icons.fact_check_outlined),
      if (s == null) ...[
        card('Aucun appel créé pour cette séance.'),
        if (staff)
          action(
              needs: 'attendance.open', 'Préparer l’appel',
              Icons.add,
              () => perform(
                  () => api.createAttendance(institution, widget.lessonId)))
      ],
      if (s != null) ...[
        card(
            '${readableState(s.state)}\n${displayTime(context, s.opens)} – ${displayTime(context, s.closes)}'),
        if (staff) ...[
          if (s.state == 'draft')
            action(
                needs: 'attendance.open', 'Ouvrir l’appel',
                Icons.play_arrow,
                () => perform(
                    () => api.transitionAttendance(institution, s, true))),
          if (s.state == 'open') ...[
            if (_code == null)
              action(needs: 'attendance.open', 'Afficher le QR dynamique', Icons.qr_code_2,
                  () => _showCode(s)),
            if (_code != null)
              Card(
                  child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Column(children: [
                        const Text(
                            'Code de présence renouvelé automatiquement'),
                        Center(
                            child: QrImageView(
                                data: _code!,
                                size: 210,
                                backgroundColor: Colors.white)),
                        SelectableText(_code!,
                            key: const ValueKey('attendance-token'),
                            style: const TextStyle(fontSize: 11)),
                        TextButton.icon(
                            onPressed: () =>
                                Clipboard.setData(ClipboardData(text: _code!)),
                            icon: const Icon(Icons.copy),
                            label: const Text(
                                'Copier le code pour lecture immédiate')),
                        TextButton(
                            onPressed: () {
                              onClear();
                              setState(() {});
                            },
                            child: const Text('Masquer le code'))
                      ]))),
            action(needs: 'attendance.close', 'Clôturer l’appel', Icons.lock_outline, () async {
              if (await confirm(
                      'Clôturer la séance et enregistrer les absents restants ?') &&
                  mounted) {
                await perform(
                    () => api.transitionAttendance(institution, s, false));
              }
            })
          ],
        ] else ...[
          if (b.record != null)
            card(
                'Ma présence : ${readableState(b.record!.status)} • ${readableState(b.record!.review)}')
          else
            card('Aucune présence enregistrée pour moi.'),
          if (s.state == 'open' && b.record == null) ...[
            action('Associer cet appareil', Icons.phonelink_lock, () async {
              if (await confirm(
                      'Associer cette installation à mon compte ? Un changement d’appareil nécessite l’administration.') &&
                  mounted) {
                await perform(() => api.bindInstallation(institution));
              }
            }),
            action('Saisir le code de présence', Icons.qr_code_scanner,
                () async {
              final v = await fields(
                  'Code de présence', ['Code signé fourni par l’enseignant']);
              if (v != null && v[0].isNotEmpty && mounted) {
                await perform(
                    () => api.scanAttendance(institution, s.id, v[0]));
              }
            })
          ],
          if (b.absences.isEmpty)
            action('Justifier mon absence', Icons.description_outlined,
                () async {
              final v = await fields(
                  'Justificatif', ['Motif à transmettre à l’enseignant']);
              if (v != null && v[0].isNotEmpty && mounted) {
                await perform(() => api.submitAbsence(institution, s.id, v[0]));
              }
            })
        ],
      ],
      if (staff) ...[
        section('Étudiants (${b.roster.length})', Icons.groups_outlined),
        if (b.roster.isEmpty) card('Aucun étudiant éligible.'),
        for (final row in b.roster)
          Card(
              child: ListTile(
                  leading: const Icon(Icons.person_outline),
                  title: Text(row.student.name),
                  subtitle: Text(
                      '${row.student.matricule}\n${row.record == null ? 'Non enregistré' : '${readableState(row.record!.status)} • ${readableState(row.record!.review)}'}'),
                  trailing: row.record == null || s == null
                      ? null
                      : IconButton(
                          tooltip: 'Vérifier ${row.student.name}',
                          icon: const Icon(Icons.fact_check_outlined),
                          onPressed: busy
                              ? null
                              : () async {
                                  final status =
                                      await pick('Statut vérifié', const [
                                    TeachingChoice('present', 'Présent'),
                                    TeachingChoice('late', 'En retard'),
                                    TeachingChoice('absent', 'Absent'),
                                    TeachingChoice('justified', 'Justifié')
                                  ]);
                                  if (status == null || !mounted) return;
                                  final decision = await pick(
                                      'Décision', const [
                                    TeachingChoice('confirmed', 'Confirmer'),
                                    TeachingChoice('rejected', 'Rejeter')
                                  ]);
                                  if (decision == null || !mounted) return;
                                  final reason = await fields(
                                      'Motif de la vérification', ['Motif']);
                                  if (reason != null &&
                                      reason[0].isNotEmpty &&
                                      mounted) {
                                    await perform(() => api.reviewAttendance(
                                        institution,
                                        s.id,
                                        row,
                                        status,
                                        decision,
                                        reason[0]));
                                  }
                                }))),
      ],
      section('Justificatifs', Icons.description_outlined),
      if (b.absences.isEmpty) card('Aucun justificatif soumis.'),
      for (final a in b.absences)
        Card(
            child: Padding(
                padding: const EdgeInsets.all(12),
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      if (staff)
                        Text(b.roster
                                .where((r) => r.student.id == a.studentId)
                                .map((r) => r.student.name)
                                .firstOrNull ??
                            'Étudiant inscrit'),
                      Text(a.reason),
                      Text(readableState(a.state)),
                      if (a.decisionReason.isNotEmpty) Text(a.decisionReason),
                      if (staff && a.state == 'pending')
                        Wrap(spacing: 8, children: [
                          for (final decision in ['approved', 'rejected'])
                            action(
                                decision == 'approved'
                                    ? 'Approuver'
                                    : 'Refuser',
                                decision == 'approved'
                                    ? Icons.check
                                    : Icons.close, () async {
                              final reason = await fields(
                                  'Décision sur le justificatif', ['Motif']);
                              if (reason != null &&
                                  reason[0].isNotEmpty &&
                                  mounted) {
                                await perform(() => api.decideAbsence(
                                    institution, a, decision, reason[0]));
                              }
                            })
                        ])
                    ])))
    ];
  }
}
