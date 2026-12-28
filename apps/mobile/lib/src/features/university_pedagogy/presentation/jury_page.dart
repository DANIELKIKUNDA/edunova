import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/di/providers.dart';
import '../../campus/domain/campus_workspace.dart';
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
bool juryOfficer(CampusWorkspaceRole r) => const {
      CampusWorkspaceRole.owner,
      CampusWorkspaceRole.rector,
      CampusWorkspaceRole.academicAdmin,
    }.contains(r);
String _decision(String x) => switch (x) {
      'pass' => 'Réussite',
      'retake' => 'Rattrapage',
      'deferred' => 'Ajourné',
      'approve' => 'Approuve',
      'reject' => 'Rejette',
      'abstain' => 'Abstention',
      'president' => 'Président',
      'secretary' => 'Secrétaire',
      'member' => 'Membre',
      _ => readableState(x),
    };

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
  bool allowed(CampusWorkspaceRole role) =>
      juryOfficer(role) || role == CampusWorkspaceRole.student;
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
    final v = await fields('Nouvelle délibération', [
      'Nom de la session',
      'Crédits minimum exigés',
      'Quorum de membres votants',
    ]);
    if (v == null || !mounted) return;
    final credits = double.tryParse(v[1].replaceAll(',', '.')),
        quorum = int.tryParse(v[2]);
    if (v[0].isEmpty ||
        credits == null ||
        !credits.isFinite ||
        credits < 0 ||
        credits > 600 ||
        quorum == null ||
        quorum < 1 ||
        quorum > 100) {
      invalid('Indiquez les paramètres académiques valides et le quorum.');
      return;
    }
    await perform(
      () => ref
          .read(juryCommandProvider)
          .createJury(institution, selected, v[0], credits, quorum),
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
                  '${_decision(d.outcome.decision)} • ${d.outcome.earned} crédits / ${d.outcome.required} requis\n${d.outcome.reason}',
                ),
              ),
            ),
        ] else ...[
          section('Sessions de délibération', Icons.gavel_outlined),
          if (b.options.isNotEmpty)
            action('Créer une session de jury', Icons.add, () => _create(b))
          else
            card('Aucune promotion avec un programme publié et des étudiants.'),
          if (b.sessions.isEmpty) card('Aucune session de jury.'),
          for (final s in b.sessions)
            Card(
              child: ListTile(
                leading: const Icon(Icons.fact_check_outlined),
                title: Text(s.name),
                subtitle: Text(
                  '${readableState(s.state)} • quorum : ${s.quorum} • crédits minimum : ${s.minCredits}',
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
  bool allowed(CampusWorkspaceRole role) => juryOfficer(role);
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
        action('Nommer un membre', Icons.person_add_alt, () => _appoint(b)),
      section('Dossiers à délibérer', Icons.school_outlined),
      if (b.students.isEmpty)
        card('Aucun étudiant admissible à la délibération.'),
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
                      'Évaluer le dossier',
                      Icons.rule,
                      () => _evaluate(student),
                    ),
                ] else ...[
                  Text(
                    '${_decision(student.outcome!.decision)} • ${student.outcome!.earned} / ${student.outcome!.required} crédits',
                  ),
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
                      'Voter',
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
        action('Verrouiller la délibération', Icons.lock_outline, () async {
          if (await confirm(
                'Verrouiller les résultats et les votes ? Le serveur vérifie le quorum et les preuves académiques.',
              ) &&
              mounted) {
            await perform(() => api.transitionJury(institution, s, 'lock'));
          }
        }),
      if (b.minutes != null)
        card(
          'Procès-verbal généré • ${b.minutes!.outcomeCount} décision(s)\nEmpreinte : ${b.minutes!.digest}',
        ),
      if (s.state == 'locked' && b.minutes == null)
        action(
          'Générer le procès-verbal',
          Icons.description_outlined,
          () => perform(() => api.generateJuryMinutes(institution, s.id)),
        ),
      if (s.state == 'locked' && b.minutes != null)
        action('Publier les décisions', Icons.publish, () async {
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
