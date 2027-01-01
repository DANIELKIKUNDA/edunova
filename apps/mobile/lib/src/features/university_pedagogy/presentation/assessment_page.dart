import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import '../../campus/domain/campus_workspace.dart';
import '../domain/assessment_models.dart';
import '../domain/teaching_models.dart';
import 'secure_board.dart';

class AssessmentPage extends ConsumerStatefulWidget {
  const AssessmentPage(
      {super.key, required this.institutionId, required this.offeringId});
  final String institutionId, offeringId;
  @override
  ConsumerState<AssessmentPage> createState() => _AssessmentPageState();
}

class _AssessmentPageState
    extends SecureBoardState<AssessmentPage, GradebookBoard> {
  @override
  String get institution => widget.institutionId;
  @override
  String get title => 'Évaluations et notes';
  @override
  Future<GradebookBoard> readBoard(CampusWorkspace w) =>
      ref.read(assessmentReadProvider).gradebook(institution, widget.offeringId,
          student: w.role == CampusWorkspaceRole.student);
  double? _number(String text) {
    final n = double.tryParse(text.replaceAll(',', '.'));
    return n != null && n.isFinite ? n : null;
  }

  Future<void> _component(GradebookView g) async {
    final kind = await pick('Type d’évaluation', const [
      TeachingChoice('exam', 'Examen'),
      TeachingChoice('test', 'Interrogation'),
      TeachingChoice('practical', 'Travaux pratiques'),
      TeachingChoice('oral', 'Oral'),
      TeachingChoice('assignment', 'Travail / devoir'),
      TeachingChoice('other', 'Autre')
    ]);
    if (kind == null || !mounted) return;
    String? assignment;
    if (kind == 'assignment') {
      try {
        await checkAuthorization();
        final available = await ref
            .read(assessmentReadProvider)
            .assignments(institution, widget.offeringId);
        if (!mounted) return;
        assignment = await pick('Travail lié (facultatif)',
            [const TeachingChoice('manual', 'Saisie manuelle'), ...available]);
        if (assignment == null) return;
        if (assignment == 'manual') assignment = null;
      } catch (e) {
        await reload(notice: boardError(e));
        return;
      }
    }
    final v = await fields('Nouvelle évaluation',
        ['Intitulé', 'Pondération (%)', 'Maximum de points'],
        initial: ['', '100', '20']);
    if (v == null || !mounted) return;
    final weight = _number(v[1]), max = _number(v[2]);
    if (v[0].isEmpty ||
        weight == null ||
        weight <= 0 ||
        weight > 100 ||
        max == null ||
        max <= 0) {
      invalid('Renseignez une pondération et un maximum valides.');
      return;
    }
    await perform(() => ref
        .read(assessmentCommandProvider)
        .addComponent(institution, g.id, v[0], kind, weight, max, assignment));
  }

  Future<void> _create() async {
    final v = await fields('Nouveau carnet', ['Titre', 'Seuil de réussite (%)'],
        initial: ['Résultats académiques', '50']);
    if (v == null || !mounted) return;
    final threshold = _number(v[1]);
    if (v[0].isEmpty || threshold == null || threshold < 0 || threshold > 100) {
      invalid('Renseignez un seuil entre 0 et 100.');
      return;
    }
    await perform(() => ref
        .read(assessmentCommandProvider)
        .createBook(institution, widget.offeringId, v[0], threshold));
  }

  Future<void> _mark(
      GradebookBoard board, GradebookView g, GradeComponentView c) async {
    final id = await pick(
        'Choisir l’étudiant',
        board.students
            .map((s) => TeachingChoice(s.id, '${s.name} • ${s.matricule}'))
            .toList());
    if (id == null || !mounted) return;
    final student = board.students.firstWhere((s) => s.id == id),
        previous = board.mark(c.id, id);
    final attendance = await pick('Présence à l’évaluation', const [
      TeachingChoice('present', 'Présent'),
      TeachingChoice('absent', 'Absent'),
      TeachingChoice('justified_absence', 'Absence justifiée'),
      TeachingChoice('exempt', 'Dispensé')
    ]);
    if (attendance == null || !mounted) return;
    double? score;
    String note = '';
    if (attendance == 'present') {
      final v = await fields('Note de ${student.name}',
          ['Points sur ${c.maximum}', 'Observation (facultative)'],
          initial: [previous?.score?.toString() ?? '', previous?.note ?? '']);
      if (v == null || !mounted) return;
      score = _number(v[0]);
      note = v[1];
      if (score == null || score < 0 || score > c.maximum) {
        invalid('La note doit être comprise entre 0 et ${c.maximum}.');
        return;
      }
    } else {
      final v = await fields('Observation', ['Motif / observation'],
          initial: [previous?.note ?? '']);
      if (v == null || !mounted) return;
      note = v[0];
      if ((attendance == 'justified_absence' || attendance == 'exempt') &&
          note.isEmpty) {
        invalid('Indiquez un motif.');
        return;
      }
    }
    final decision = await pick('Enregistrement', const [
      TeachingChoice('draft', 'Brouillon'),
      TeachingChoice('validated', 'Valider la note')
    ]);
    if (decision == null || !mounted) return;
    await perform(() => ref.read(assessmentCommandProvider).mark(
        institution,
        g.id,
        c,
        student,
        previous,
        score,
        attendance,
        note,
        decision == 'validated'));
  }

  Future<void> _exam(GradebookView g, GradeComponentView c) async {
    final kind = await pick('Type de session', const [
      TeachingChoice('regular', 'Ordinaire'),
      TeachingChoice('makeup', 'Rattrapage'),
      TeachingChoice('special', 'Spéciale')
    ]);
    if (kind == null || !mounted) return;
    final v = await fields('Planifier un examen', [
      'Début (AAAA-MM-JJ HH:mm)',
      'Fin (AAAA-MM-JJ HH:mm)',
      'Salle',
      'Consignes'
    ]);
    if (v == null || !mounted) return;
    final start = DateTime.tryParse(v[0]), end = DateTime.tryParse(v[1]);
    if (start == null || end == null || !end.isAfter(start)) {
      invalid('Renseignez deux dates horaires valides.');
      return;
    }
    await perform(() => ref
        .read(assessmentCommandProvider)
        .scheduleExam(institution, g.id, c.id, kind, start, end, v[2], v[3]));
  }

  Future<void> _transition(GradebookView g, String action, String prompt,
      {bool reason = false}) async {
    String? detail;
    if (reason) {
      final v = await fields(prompt, ['Motif obligatoire']);
      if (v == null || v[0].isEmpty || !mounted) return;
      detail = v[0];
    } else {
      if (!await confirm(prompt) || !mounted) return;
    }
    await perform(() => ref
        .read(assessmentCommandProvider)
        .transitionBook(institution, g, action, reason: detail));
  }

  @override
  List<Widget> content(GradebookBoard b, CampusWorkspace w) {
    final staff = staffFor(w, 'marks.view'), g = b.book, r = b.result;
    return [
      section(staff ? 'Carnet de notes' : 'Mon résultat officiel',
          Icons.assessment_outlined),
      if (!staff) ...[
        if (r == null)
          card(
              'Aucun résultat publié. Les notes de travail restent confidentielles.')
        else
          Card(
              child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('${r.percent.toStringAsFixed(2)} %',
                            style: Theme.of(context).textTheme.displaySmall),
                        Text(r.complete
                            ? (r.passed ? 'Réussite' : 'Non validé')
                            : 'Résultat incomplet'),
                        for (final part in r.components) Text(part)
                      ])))
      ] else if (g == null) ...[
        card('Aucun carnet créé pour ce cours.'),
        action(needs: 'marks.create', 'Créer le carnet de notes', Icons.add, _create)
      ] else ...[
        card(
            '${g.title}\n${readableState(g.state)} • seuil : ${g.passPercent} %\n${b.students.length} étudiants • ${b.components.fold<double>(0, (total, c) => total + c.weight)} % de pondération'),
        Wrap(spacing: 8, runSpacing: 8, children: [
          if (g.state == 'draft') ...[
            action(needs: 'marks.create', 'Ajouter une évaluation', Icons.add, () => _component(g)),
            action(
                needs: 'marks.open', 'Ouvrir la saisie',
                Icons.play_arrow,
                () => _transition(g, 'open',
                    'Ouvrir la saisie des notes avec cette pondération ?')),
          ],
          if (g.state == 'open' && b.components.isNotEmpty)
            action(
                needs: 'marks.enter', 'Importer des cotes',
                Icons.upload_file_outlined, () async {
              await context.push(
                  '/campus/pedagogy/$institution/${widget.offeringId}/marks-list');
              if (mounted) await reload();
            }),
          if (g.state == 'open')
            action(
                needs: 'marks.lock', 'Verrouiller le carnet',
                Icons.lock_outline,
                () => _transition(g, 'lock',
                    'Verrouiller toutes les notes avant la publication ?')),
          if (g.state == 'locked') ...[
            action(
                needs: 'marks.publish', 'Publier les résultats',
                Icons.publish,
                () => _transition(g, 'publish',
                    'Publier les résultats officiels aux étudiants ?')),
            if (w.permissions != null || academicOfficer(w.role))
              action(
                  needs: 'marks.unlock', 'Déverrouiller exceptionnellement',
                  Icons.lock_open,
                  () => _transition(
                      g, 'unlock-exceptionally', 'Déverrouillage exceptionnel',
                      reason: true))
          ]
        ]),
        section('Évaluations', Icons.list_alt_outlined),
        if (b.components.isEmpty) card('Aucune évaluation définie.'),
        for (final c in b.components)
          Card(
              child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(c.title,
                            style: Theme.of(context).textTheme.titleMedium),
                        Text(
                            '${readableState(c.kind)} • ${c.weight} % • sur ${c.maximum}'),
                        for (final student in b.students)
                          ListTile(
                              contentPadding: EdgeInsets.zero,
                              leading: const Icon(Icons.person_outline),
                              title: Text(student.name),
                              subtitle: Text(student.matricule),
                              trailing: Text(
                                  _markLabel(b.mark(c.id, student.id), c))),
                        Wrap(spacing: 8, runSpacing: 8, children: [
                          if (g.state == 'open' && b.students.isNotEmpty)
                            action(needs: 'marks.enter', 'Saisir une note : ${c.title}', Icons.edit_note,
                                () => _mark(b, g, c)),
                          if (g.state == 'open' && c.assignmentId != null)
                            action(
                                needs: 'marks.import', 'Importer les résultats du TP', Icons.download,
                                () async {
                              if (await confirm(
                                      'Importer les résultats publiés du travail lié ?') &&
                                  mounted) {
                                await perform(() => ref
                                    .read(assessmentCommandProvider)
                                    .importAssignment(institution, g.id, c.id));
                              }
                            }),
                          if (c.supportsExam &&
                              (g.state == 'draft' || g.state == 'open'))
                            action(needs: 'marks.exams', 'Planifier un examen', Icons.event_available,
                                () => _exam(g, c)),
                        ])
                      ]))),
      ],
      section('Calendrier des examens', Icons.calendar_month_outlined),
      if (b.exams.isEmpty) card('Aucune session d’examen planifiée.'),
      for (final e in b.exams)
        Card(
            child: Padding(
                padding: const EdgeInsets.all(12),
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      ListTile(
                          contentPadding: EdgeInsets.zero,
                          leading: const Icon(Icons.event_note),
                          title: Text(e.title),
                          subtitle: Text(
                              '${readableState(e.kind)} • ${readableState(e.state)}\n${displayTime(context, e.starts)} – ${displayTime(context, e.ends)}')),
                      if (e.room.isNotEmpty) Text('Salle : ${e.room}'),
                      if (e.instructions.isNotEmpty) Text(e.instructions),
                      if (staff && e.state == 'scheduled')
                        Wrap(spacing: 8, runSpacing: 8, children: [
                          action(needs: 'marks.exams', 'Clôturer l’examen', Icons.check, () async {
                            if (await confirm('Clôturer cette session ?') &&
                                mounted) {
                              await perform(() => ref
                                  .read(assessmentCommandProvider)
                                  .transitionExam(
                                      institution, e, 'closed', ''));
                            }
                          }),
                          action(needs: 'marks.exams', 'Annuler l’examen', Icons.cancel_outlined,
                              () async {
                            final v =
                                await fields('Annuler l’examen', ['Motif']);
                            if (v != null && v[0].isNotEmpty && mounted) {
                              await perform(() => ref
                                  .read(assessmentCommandProvider)
                                  .transitionExam(
                                      institution, e, 'cancelled', v[0]));
                            }
                          })
                        ])
                    ])))
    ];
  }

  String _markLabel(MarkView? m, GradeComponentView c) => m == null
      ? 'Non saisi'
      : m.score != null
          ? '${m.score}/${c.maximum}\n${readableState(m.state)}'
          : '${readableState(m.attendance)}\n${readableState(m.state)}';
}
