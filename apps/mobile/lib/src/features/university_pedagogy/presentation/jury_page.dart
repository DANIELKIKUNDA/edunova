import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/di/providers.dart';
import '../../campus/domain/campus_workspace.dart';
import '../../resits/presentation/resit_pages.dart';
import '../../university_finance/infrastructure/receipt_file_export.dart';
import '../application/jury_ports.dart';
import '../domain/jury_models.dart';
import '../domain/teaching_models.dart';
import '../infrastructure/api_teaching.dart';
import 'secure_board.dart';

final _juryApi = Provider<ApiTeaching>(
  (ref) => ApiTeaching(
    ref.watch(apiClientProvider),
    ref.watch(identityRepositoryProvider),
  ),
);
final juryReadProvider = Provider<JuryReadPort>((ref) => ref.watch(_juryApi));
final juryCommandProvider = Provider<JuryCommandPort>(
  (ref) => ref.watch(_juryApi),
);
bool juryReader(CampusWorkspace w) =>
    w.permissions?.contains('jury.view') ?? juryOfficer(w.role);

bool juryOfficer(CampusWorkspaceRole r) => const {
      CampusWorkspaceRole.owner,
      CampusWorkspaceRole.rector,
      CampusWorkspaceRole.academicAdmin,
    }.contains(r);
String _decision(String x) => switch (x) {
      'pass' => 'Réussite',
      'retake' => 'Rattrapage',
      'carry' => 'Admis avec dettes',
      'deferred' => 'Reporté, cotes manquantes',
      'approve' => 'Approuve',
      'reject' => 'Rejette',
      'abstain' => 'Abstention',
      'president' => 'Président',
      'secretary' => 'Secrétaire',
      'member' => 'Membre',
      _ => readableState(x),
    };

/// Marks are written the French way, with two decimals.
String _mark(double? value) =>
    value == null ? '-' : value.toStringAsFixed(2).replaceAll('.', ',');
String _credits(double value) => value == value.roundToDouble()
    ? value.toInt().toString()
    : value.toString().replaceAll('.', ',');
/// « Histologie, Chimie et 3 autres ».
String _some(List<String> names) => names.length <= 4
    ? names.join(', ')
    : '${names.take(3).join(', ')} et ${names.length - 3} autres';
String _files(int n) => n == 1 ? '1 dossier' : '$n dossiers';
String _result(JuryOutcomeView o) => [
      _decision(o.decision),
      if (o.average != null) '${_mark(o.average)} / 20',
      if (o.honour != null) o.honour!,
      '${_credits(o.earned)} crédits / ${_credits(o.required)}',
    ].join(' • ');

class JuryPage extends ConsumerStatefulWidget {
  const JuryPage({super.key, required this.institutionId});
  final String institutionId;
  @override
  ConsumerState<JuryPage> createState() => _JuryPageState();
}

class _JuryPageState extends SecureBoardState<JuryPage, JuryHomeView> {
  @override
  String get institution => widget.institutionId;
  @override
  String get title => 'Jury et délibérations';
  @override
  bool allowedIn(CampusWorkspace w) =>
      w.role == CampusWorkspaceRole.student || juryReader(w);
  @override
  Future<JuryHomeView> readBoard(CampusWorkspace w) => ref
      .read(juryReadProvider)
      .juryHome(institution, student: w.role == CampusWorkspaceRole.student);
  Future<void> _create(JuryHomeView b) async {
    final cohort = await pick(
      'Promotion et programme homologué',
      b.options.map((o) => TeachingChoice(o.cohort, o.label)).toList(),
    );
    if (cohort == null || !mounted) return;
    final selected = b.options.firstWhere((o) => o.cohort == cohort);
    final compensation = await pick('Compensation des cotes', const [
      TeachingChoice('both', 'Dans l’UE et dans le semestre'),
      TeachingChoice('unit', 'Dans l’UE seulement'),
      TeachingChoice('none', 'Aucune compensation'),
    ]);
    if (compensation == null || !mounted) return;
    final honours = await pick('Mentions', const [
      TeachingChoice('distinction', 'Satisfaction, Distinction, Grande distinction'),
      TeachingChoice('bien', 'Passable, Assez bien, Bien, Très bien'),
      TeachingChoice('none', 'Sans mention'),
    ]);
    if (honours == null || !mounted) return;
    final v = await fields('Nouvelle délibération', [
      'Nom de la session',
      'Crédits minimum exigés',
      'Quorum de membres votants',
      'Semestres à délibérer (exemple : 1 ou 1,2)',
      'Note éliminatoire sur 20 (vide si aucune)',
      'Crédits de dette admis (0 si aucun)',
    ], initial: [
      selected.afterResits ? 'Deuxième session' : '',
      '30',
      '1',
      '1',
      '',
      // A frequent limit: 12 credits missing in a semester. Each jury sets its own.
      selected.afterResits ? '12' : '0',
    ]);
    if (v == null || !mounted) return;
    final credits = double.tryParse(v[1].replaceAll(',', '.')),
        quorum = int.tryParse(v[2]);
    final semesters =
        v[3].split(',').map((s) => int.tryParse(s.trim())).toList();
    final eliminatory = double.tryParse(v[4].replaceAll(',', '.'));
    final debt = v[5].isEmpty ? 0.0 : double.tryParse(v[5].replaceAll(',', '.'));
    if (v[0].isEmpty ||
        credits == null ||
        !credits.isFinite ||
        credits < 0 ||
        credits > 600 ||
        quorum == null ||
        quorum < 1 ||
        quorum > 100 ||
        debt == null ||
        !(debt >= 0 && debt <= 60) ||
        semesters.any((s) => s == null || s < 1 || s > 100) ||
        (v[4].isNotEmpty &&
            (eliminatory == null || eliminatory < 0 || eliminatory > 10))) {
      invalid('Indiquez les paramètres académiques valides et le quorum.');
      return;
    }
    await perform(
      () => ref
          .read(juryCommandProvider)
          .createJury(
            institution,
            selected,
            v[0],
            credits,
            quorum,
            JuryRules(
              semesters: semesters.nonNulls.toList(),
              inUnit: compensation != 'none',
              inSemester: compensation == 'both',
              honours: honours,
              eliminatory: eliminatory,
              debt: debt,
            ),
          ),
    );
  }

  @override
  List<Widget> content(JuryHomeView b, CampusWorkspace w) => [
        if (w.role == CampusWorkspaceRole.student) ...[
          section('Mes décisions officielles', Icons.verified_outlined),
          if (b.decisions.isEmpty)
            card('Aucune décision de jury publiée pour votre dossier.'),
          for (final d in b.decisions)
            Card(
              child: ListTile(
                leading: const Icon(Icons.workspace_premium_outlined),
                title: Text(d.session.name),
                subtitle: Text(
                  '${_result(d.outcome)} requis\n${d.outcome.reason}',
                ),
              ),
            ),
        ] else ...[
          section('Sessions de délibération', Icons.gavel_outlined),
          if (b.options.isNotEmpty)
            action(needs: 'jury.create', 'Créer une session de jury', Icons.add, () => _create(b))
          else
            card('Aucune promotion avec un programme publié et des étudiants.'),
          if (b.sessions.isEmpty) card('Aucune session de jury.'),
          for (final s in b.sessions)
            Card(
              child: ListTile(
                leading: const Icon(Icons.fact_check_outlined),
                title: Text(s.name),
                subtitle: Text(
                  [
                    if (s.place.isNotEmpty) s.place,
                    '${readableState(s.state)} • quorum : ${s.quorum} • crédits minimum : ${_credits(s.minCredits)}',
                  ].join('\n'),
                ),
                trailing: const Icon(Icons.chevron_right),
                onTap: busy
                    ? null
                    : () => context.push(
                          '/campus/jury/${Uri.encodeComponent(institution)}/${Uri.encodeComponent(s.id)}',
                        ),
              ),
            ),
        ],
      ];
}

class JurySessionPage extends ConsumerStatefulWidget {
  const JurySessionPage({
    super.key,
    required this.institutionId,
    required this.sessionId,
  });
  final String institutionId, sessionId;
  @override
  ConsumerState<JurySessionPage> createState() => _JurySessionPageState();
}

class _JurySessionPageState
    extends SecureBoardState<JurySessionPage, JuryBoard> {
  @override
  String get institution => widget.institutionId;
  @override
  String get title => 'Session de jury';
  @override
  bool allowedIn(CampusWorkspace w) => juryReader(w);
  @override
  Future<JuryBoard> readBoard(CampusWorkspace w) =>
      ref.read(juryReadProvider).juryBoard(institution, widget.sessionId);
  JuryCommandPort get api => ref.read(juryCommandProvider);
  Future<void> _appoint(JuryBoard board) async {
    final member = await pick(
      'Responsable académique',
      board.eligible.map((m) => TeachingChoice(m.accountId, m.name)).toList(),
    );
    if (member == null || !mounted) return;
    final role = await pick('Fonction au jury', const [
      TeachingChoice('president', 'Président'),
      TeachingChoice('secretary', 'Secrétaire'),
      TeachingChoice('member', 'Membre'),
    ]);
    if (role == null || !mounted) return;
    final voting = await pick('Droit de vote', const [
      TeachingChoice('yes', 'Avec droit de vote'),
      TeachingChoice('no', 'Sans droit de vote'),
    ]);
    if (voting == null || !mounted) return;
    await perform(
      () => api.appointJuryMember(
        institution,
        widget.sessionId,
        member,
        role,
        voting == 'yes',
      ),
    );
  }

  Future<void> _evaluate(JuryStudentView student) async {
    final v = await fields('Évaluer ${student.name}', [
      'Motif de la délibération',
    ]);
    if (v == null || !mounted || v[0].isEmpty) return;
    await perform(
      () => api.evaluateJuryStudent(
        institution,
        widget.sessionId,
        student.id,
        v[0],
      ),
    );
  }

  Future<void> _vote(JuryStudentView student) async {
    final vote = await pick('Vote sur ${student.name}', const [
      TeachingChoice('approve', 'Approuver'),
      TeachingChoice('reject', 'Rejeter'),
      TeachingChoice('abstain', 'S’abstenir'),
    ]);
    if (vote == null || !mounted) return;
    final rationale = await fields('Motif du vote', [
      'Justification obligatoire',
    ]);
    if (rationale == null || !mounted || rationale[0].isEmpty) return;
    await perform(
      () => api.voteJury(
        institution,
        widget.sessionId,
        student.id,
        vote,
        rationale[0],
      ),
    );
  }

  Future<void> _together(
    String heading,
    String label,
    Future<void> Function(String reason) write,
  ) async {
    final v = await fields(heading, [label]);
    if (v == null || !mounted || v[0].isEmpty) return;
    await perform(() => write(v[0]));
  }

  /// Closing on missing marks is allowed, never by accident: a reason is asked.
  Future<void> _lock(JuryBoard b) async {
    if (!b.students.any((s) => s.complete)) {
      return invalid(
          'Aucun dossier n’est complet. Attendez les cotes, puis calculez la promotion.');
    }
    String? because;
    if (b.waiting > 0) {
      because = (await fields('Reporter ${_files(b.waiting)}', [
        'Pourquoi ces cotes manquent',
      ]))
          ?.first;
      if (because == null || !mounted) return;
      if (because.isEmpty) return invalid('Écrivez le motif du report.');
    }
    final sure = await confirm(b.waiting > 0
        ? 'Verrouiller les résultats et les votes ? ${_files(b.waiting)} sans toutes les cotes '
            '${b.waiting == 1 ? 'sera jugé' : 'seront jugés'} à une prochaine session.'
        : 'Verrouiller les résultats et les votes ?');
    if (!sure || !mounted) return;
    await perform(() => api.transitionJury(institution, b.session, 'lock',
        postponedBecause: because));
  }

  /// One sheet per course, holding only the students who failed it.
  Future<void> _resits(JuryBoard b) async {
    final kept = await pick('Quelle cote garder ?', const [
      TeachingChoice('best', 'La meilleure des deux'),
      TeachingChoice('last', 'Celle du rattrapage'),
      TeachingChoice('capped', 'La meilleure, sans dépasser la réussite'),
    ]);
    if (kept == null || !mounted) return;
    final v = await fields('Préparer le rattrapage', ['Nom'],
        initial: ['Rattrapage']);
    if (v == null || v[0].isEmpty || !mounted) return;
    var opened = false;
    await perform(() async {
      await ref
          .read(resitCommandsProvider)
          .open(institution, widget.sessionId, v[0], kept);
      opened = true;
    });
    if (opened && mounted) {
      await context.push('/campus/resits/${Uri.encodeComponent(institution)}');
    }
  }

  Widget _awaited(JuryBoard b) => Card(
        child: Column(
          children: [
            for (final (course, students) in b.awaitedCourses.take(6))
              ListTile(
                leading: const Icon(Icons.edit_note_rounded),
                title: Text(course),
                subtitle: Text(students == b.students.length
                    ? 'Toute la promotion attend cette cote.'
                    : students == 1
                        ? '1 étudiant attend cette cote.'
                        : '$students étudiants attendent cette cote.'),
              ),
            if (b.awaitedCourses.length > 6)
              ListTile(title: Text('et ${b.awaitedCourses.length - 6} autres cours')),
          ],
        ),
      );

  String _name(JuryBoard b, String id) =>
      b.members
          .where((m) => m.accountId == id)
          .map((m) => m.name)
          .firstOrNull ??
      'Membre du jury';
  @override
  List<Widget> content(JuryBoard b, CampusWorkspace w) {
    final s = b.session, draft = s.state == 'draft';
    final ownVoting = b.members.any(
      (m) => m.accountId == w.accountId && m.active && m.voting,
    );
    return [
      section(s.name, Icons.gavel_outlined),
      card(
        '${readableState(s.state)} • quorum : ${s.quorum} • crédits minimum : ${s.minCredits}',
      ),
      if (b.resitsReady)
        action(
            needs: 'jury.create',
            'Préparer le rattrapage',
            Icons.replay_rounded,
            () => _resits(b)),
      section('Composition du jury', Icons.groups_outlined),
      if (b.members.isEmpty) card('Aucun membre nommé.'),
      for (final m in b.members)
        Card(
          child: ListTile(
            leading: Icon(
              m.active ? Icons.person_outline : Icons.person_off_outlined,
            ),
            title: Text(m.name),
            subtitle: Text(
              '${_decision(m.role)} • ${m.voting ? 'Votant' : 'Sans vote'} • ${m.active ? 'Actif' : 'Non autorisé'}',
            ),
          ),
        ),
      if (draft && b.eligible.isNotEmpty)
        action(needs: 'jury.members', 'Nommer un membre', Icons.person_add_alt, () => _appoint(b)),
      if (draft && b.awaitedCourses.isNotEmpty) ...[
        section('Cotes manquantes', Icons.hourglass_top_rounded),
        _awaited(b),
      ],
      if (s.postponedBecause != null)
        card('Dossiers reportés à une prochaine session : ${s.postponedBecause}'),
      section('Dossiers à délibérer', Icons.school_outlined),
      if (b.students.isEmpty)
        card('Aucun étudiant admissible à la délibération.'),
      Wrap(
        spacing: 8,
        runSpacing: 8,
        children: [
          if (s.lmd)
            action(
              needs: 'jury.documents', 'Grille et palmarès',
              Icons.table_chart_outlined,
              () => context.push(
                '/campus/jury/${Uri.encodeComponent(institution)}/${Uri.encodeComponent(s.id)}/grid',
              ),
            ),
          if (draft && b.students.length > 1)
            action(
              needs: 'jury.evaluate', 'Calculer toute la promotion',
              Icons.calculate_outlined,
              () => _together(
                'Calculer toute la promotion',
                'Motif de la délibération',
                (r) => api.evaluateWholeJury(institution, s.id, r),
              ),
            ),
          if (draft &&
              ownVoting &&
              b.students.where((s) => s.complete).length > 1)
            action(
              needs: 'jury.vote', 'Adopter tous les dossiers restants',
              Icons.done_all,
              () => _together(
                'Adopter tous les dossiers restants',
                'Justification obligatoire',
                (r) => api.adoptWholeJury(institution, s.id, r),
              ),
            ),
        ],
      ),
      for (final student in b.students)
        Card(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  student.name,
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                Text(student.matricule),
                if (student.outcome == null) ...[
                  const Text('Non évalué'),
                  if (draft)
                    action(
                      needs: 'jury.evaluate', 'Évaluer le dossier',
                      Icons.rule,
                      () => _evaluate(student),
                    ),
                ] else if (student.postponed)
                  Text(student.missing.isEmpty
                      ? _decision('deferred')
                      : 'Reporté, il manque : ${_some(student.missing)}')
                else ...[
                  Text(
                    _result(student.outcome!),
                  ),
                  if (student.again.isNotEmpty)
                    Text('${student.outcome!.decision == 'carry' ? 'En dette' : 'À repasser'} : ${_some(student.again)}'),
                  Text(student.outcome!.reason),
                  Text('${student.votes.length} vote(s) enregistré(s)'),
                  for (final v in student.votes)
                    Text(
                      '${_name(b, v.accountId)} : ${_decision(v.choice)} • ${v.rationale}',
                    ),
                  if (draft &&
                      ownVoting &&
                      !student.votes.any((v) => v.accountId == w.accountId))
                    action(
                      needs: 'jury.vote', 'Voter',
                      Icons.how_to_vote_outlined,
                      () => _vote(student),
                    ),
                ],
              ],
            ),
          ),
        ),
      section('Procès-verbal et publication', Icons.description_outlined),
      if (draft)
        action(needs: 'jury.lock', 'Verrouiller la délibération',
            Icons.lock_outline, () => _lock(b)),
      if (b.minutes != null)
        card(
          'Procès-verbal généré • ${b.minutes!.outcomeCount} décision(s)\nEmpreinte : ${b.minutes!.digest}',
        ),
      if (s.state == 'locked' && b.minutes == null)
        action(
          needs: 'jury.minutes', 'Générer le procès-verbal',
          Icons.description_outlined,
          () => perform(() => api.generateJuryMinutes(institution, s.id)),
        ),
      if (s.state == 'locked' && b.minutes != null)
        action(needs: 'jury.publish', 'Publier les décisions', Icons.publish, () async {
          if (await confirm(
                'Rendre chaque décision officielle visible uniquement à son étudiant ?',
              ) &&
              mounted) {
            await perform(() => api.transitionJury(institution, s, 'publish'));
          }
        }),
    ];
  }
}

class JuryGridPage extends ConsumerStatefulWidget {
  const JuryGridPage({
    super.key,
    required this.institutionId,
    required this.sessionId,
  });
  final String institutionId, sessionId;
  @override
  ConsumerState<JuryGridPage> createState() => _JuryGridPageState();
}

class _JuryGridPageState extends SecureBoardState<JuryGridPage, JuryGrid> {
  @override
  String get institution => widget.institutionId;
  @override
  String get title => 'Grille et palmarès';
  @override
  bool allowedIn(CampusWorkspace w) => juryReader(w);
  @override
  Future<JuryGrid> readBoard(CampusWorkspace w) =>
      ref.read(juryReadProvider).juryGrid(institution, widget.sessionId);

  Future<void> _save(String kind) async {
    if (busy || !current) return;
    setState(() => busy = true);
    String notice;
    try {
      await checkAuthorization();
      final bytes = await ref
          .read(juryReadProvider)
          .juryDocument(institution, widget.sessionId, kind);
      if (!current) return;
      notice = await exportReceiptFile('$kind.pdf', bytes)
          ? 'Document enregistré.'
          : 'Enregistrement annulé.';
    } catch (e) {
      notice = boardError(e);
    } finally {
      if (mounted) setState(() => busy = false);
    }
    invalid(notice);
  }

  @override
  List<Widget> content(JuryGrid g, CampusWorkspace w) => [
        section(g.session.name, Icons.table_chart_outlined),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            action(
              'Enregistrer la grille (PDF)',
              Icons.picture_as_pdf_outlined,
              () => _save('grille'),
            ),
            if (g.session.state != 'draft')
              action(
                'Enregistrer le palmarès (PDF)',
                Icons.emoji_events_outlined,
                () => _save('palmares'),
              ),
          ],
        ),
        if (g.session.state == 'draft')
          card('Résultats provisoires. Le palmarès sera disponible après le '
              'verrouillage de la délibération.'),
        if (g.rows.isEmpty) card('Aucun étudiant inscrit pour cette session.'),
        for (final row in g.rows)
          Card(
            child: ExpansionTile(
              leading: CircleAvatar(child: Text('${row.rank ?? '-'}')),
              title: Text(row.name),
              subtitle: Text([
                row.matricule,
                '${_mark(row.average)} / 20',
                '${_credits(row.earned)} / ${_credits(row.credits)} crédits',
                _decision(row.decision),
                if (row.honour != null) row.honour!,
              ].join(' • ')),
              children: [
                for (final unit in row.units)
                  ListTile(
                    title: Text(
                      'UE ${unit.code} • ${_mark(unit.average)} / 20 • '
                      '${_unitState(unit.outcome)}',
                    ),
                    subtitle: Text([
                      for (final (name, mark) in unit.courses)
                        '$name : ${_mark(mark)}',
                    ].join('\n')),
                  ),
              ],
            ),
          ),
      ];
}

String _unitState(String outcome) => switch (outcome) {
      'validated' => 'Validée',
      'compensated' => 'Compensée',
      'failed' => 'Non validée',
      _ => 'Cotes en attente',
    };
