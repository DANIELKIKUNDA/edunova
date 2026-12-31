import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/di/providers.dart';
import '../../../core/theme/tokens.dart';
import '../../../shared/presentation/widgets/premium_surface.dart';
import '../../campus/domain/campus_workspace.dart';
import '../../university_finance/domain/finance_models.dart';
import '../../university_pedagogy/presentation/secure_board.dart';
import '../application/student_overview_ports.dart';
import '../domain/student_overview.dart';
import '../infrastructure/api_student_overview.dart';
import 'student_overview_labels.dart';

final studentOverviewReadProvider = Provider<StudentOverviewReadPort>((ref) =>
    ApiStudentOverview(
        ref.watch(apiClientProvider), ref.watch(identityRepositoryProvider)));

bool _may(CampusWorkspace workspace, CampusWorkspaceAction action) =>
    CampusWorkspacePolicy.actions(workspace).contains(action);

/// Find a student by name, matricule or phone. Nothing is listed before a search.
class StudentSearchPage extends ConsumerStatefulWidget {
  const StudentSearchPage({super.key, required this.id});
  final String id;
  @override
  ConsumerState<StudentSearchPage> createState() => _StudentSearchState();
}

class _StudentSearchState
    extends SecureBoardState<StudentSearchPage, StudentSearchResult> {
  final _text = TextEditingController();
  String _asked = '';
  @override
  String get institution => widget.id;
  @override
  String get title => 'Trouver un étudiant';
  @override
  bool allowedIn(CampusWorkspace workspace) =>
      _may(workspace, CampusWorkspaceAction.studentSearch);
  @override
  Future<StudentSearchResult> readBoard(CampusWorkspace workspace) async =>
      canSearchStudents(_asked)
          ? await ref
              .read(studentOverviewReadProvider)
              .search(institution, _asked)
          : const StudentSearchResult.notAsked();

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  void _search() {
    if (!canSearchStudents(_text.text)) {
      invalid('Écrivez au moins deux lettres ou chiffres.');
      return;
    }
    _asked = _text.text;
    reload();
  }

  @override
  List<Widget> content(StudentSearchResult board, CampusWorkspace workspace) =>
      [
        const SizedBox(height: 12),
        TextField(
            controller: _text,
            textInputAction: TextInputAction.search,
            onSubmitted: (_) => _search(),
            decoration: InputDecoration(
                labelText: 'Nom, matricule ou téléphone',
                prefixIcon: const Icon(Icons.search),
                suffixIcon: IconButton(
                    tooltip: 'Lancer la recherche',
                    onPressed: _search,
                    icon: const Icon(Icons.arrow_forward_rounded)))),
        const SizedBox(height: 12),
        if (board.asked && board.students.isEmpty)
          const EmptyStateCard(
              icon: Icons.person_search_outlined,
              title: 'Aucun étudiant trouvé',
              message: 'Vérifiez l’orthographe ou essayez le matricule.'),
        for (final student in board.students)
          Card(
              child: ListTile(
                  leading: CircleAvatar(child: Text(student.initials)),
                  title: Text(student.name),
                  subtitle: Text([
                    student.matricule,
                    if (student.cohort != null) student.cohort!,
                    if (student.state != 'active')
                      studentStateLabel(student.state)
                  ].join(' · ')),
                  trailing: const Icon(Icons.chevron_right),
                  onTap: () => context.push(
                      '/campus/student-search/$institution/student/${student.id}'))),
        if (board.truncated)
          card('Il y a d’autres résultats. Précisez votre recherche.'),
      ];
}

/// The whole file on one screen: who, what needs attention, then the details.
class StudentOverviewPage extends ConsumerStatefulWidget {
  const StudentOverviewPage({super.key, required this.id, this.studentId});
  final String id;
  final String? studentId;
  @override
  ConsumerState<StudentOverviewPage> createState() => _StudentOverviewState();
}

enum _Tab { summary, courses, finance, requests, history }

class _StudentOverviewState
    extends SecureBoardState<StudentOverviewPage, StudentOverview> {
  _Tab _tab = _Tab.summary;
  bool get _own => widget.studentId == null;
  @override
  String get institution => widget.id;
  @override
  String get title => _own ? 'Mon dossier' : 'Dossier étudiant';
  @override
  bool allowedIn(CampusWorkspace workspace) => _may(
      workspace,
      _own
          ? CampusWorkspaceAction.myStudentRecord
          : CampusWorkspaceAction.studentSearch);
  @override
  Future<StudentOverview> readBoard(CampusWorkspace workspace) {
    final reads = ref.read(studentOverviewReadProvider);
    return _own
        ? reads.mine(institution)
        : reads.overview(institution, widget.studentId!);
  }

  @override
  List<Widget> content(StudentOverview board, CampusWorkspace workspace) {
    final tabs = [
      (_Tab.summary, 'Résumé'),
      if (board.academics != null) (_Tab.courses, 'Cours et cotes'),
      if (board.finance != null) (_Tab.finance, 'Frais'),
      if (board.requests != null || board.documents != null)
        (_Tab.requests, 'Demandes et pièces'),
      if (board.history != null) (_Tab.history, 'Historique'),
    ];
    final manage = _own
        ? '/campus/my-student-record/$institution'
        : _may(workspace, CampusWorkspaceAction.studentRecords)
            ? '/campus/student-records/$institution/dossier/${widget.studentId}'
            : null;
    return [
      const SizedBox(height: 12),
      _Header(board),
      const SizedBox(height: 12),
      _Attention(board.attention),
      const SizedBox(height: 12),
      Wrap(spacing: 8, runSpacing: 8, children: [
        for (final (tab, label) in tabs)
          ChoiceChip(
              label: Text(label),
              selected: _tab == tab,
              onSelected: (_) => setState(() => _tab = tab))
      ]),
      const SizedBox(height: 12),
      ...switch (_tab) {
        _Tab.summary => _summary(board),
        _Tab.courses => _courses(board.academics!),
        _Tab.finance => _finance(board.finance!),
        _Tab.requests => _requests(board),
        _Tab.history => _lines(board.history!, 'Aucun événement',
            (line) => studentEventLabel(line.kind)),
      },
      if (!_own && workspace.may('holds.view')) ...[
        const SizedBox(height: 16),
        OutlinedButton.icon(
            onPressed: () async {
              await context.push(
                  '/campus/student-search/$institution/student/${widget.studentId}/holds');
              if (mounted) await reload();
            },
            icon: const Icon(Icons.pan_tool_outlined),
            label: const Text('Blocages et dérogations')),
      ],
      if (manage != null) ...[
        const SizedBox(height: 16),
        OutlinedButton.icon(
            onPressed: () async {
              await context.push(manage);
              if (mounted) await reload();
            },
            icon: const Icon(Icons.folder_open_outlined),
            label: Text(
                _own ? 'Voir mes inscriptions' : 'Modifier les inscriptions')),
      ],
    ];
  }

  List<Widget> _summary(StudentOverview board) {
    final academics = board.academics, finance = board.finance;
    return [
      LayoutBuilder(builder: (context, box) {
        final columns = box.maxWidth >= EduNovaLayout.compactBreakpoint ? 3 : 1;
        final width = (box.maxWidth - 12 * (columns - 1)) / columns;
        return Wrap(spacing: 12, runSpacing: 12, children: [
          for (final tile in [
            if (academics != null)
              _Fact(
                  Icons.school_outlined,
                  'Crédits validés',
                  '${plainNumber(academics.earned)} sur ${plainNumber(academics.total)}',
                  progress: academics.ratio),
            if (academics != null)
              _Fact(
                  Icons.event_available_outlined,
                  'Présence aux cours',
                  board.attendancePercent == null
                      ? 'Pas encore mesurée'
                      : '${board.attendancePercent} %'),
            if (finance != null)
              _Fact(Icons.payments_outlined, 'Frais',
                  finance.upToDate ? 'En ordre' : 'En retard'),
          ])
            SizedBox(width: width, child: tile)
        ]);
      }),
      section('Inscriptions', Icons.event_note_outlined),
      if (board.registrations.isEmpty) card('Aucune inscription.'),
      for (final item in board.registrations)
        Card(
            child: ListTile(
                title: Text(item.year ?? 'Année non renseignée'),
                subtitle: Text([
                  if (item.cohort != null) item.cohort!,
                  studentStateLabel(item.state)
                ].join(' · ')))),
      if (board.phone != null || board.email != null) ...[
        section('Contacts', Icons.call_outlined),
        if (board.phone != null)
          Card(child: ListTile(title: SelectableText(board.phone!))),
        if (board.email != null)
          Card(child: ListTile(title: SelectableText(board.email!))),
      ],
    ];
  }

  List<Widget> _courses(OverviewAcademics academics) {
    final semesters = {for (final c in academics.courses) c.semester}.toList()
      ..sort((a, b) => (a ?? 0).compareTo(b ?? 0));
    return [
      Text(academics.marksHidden
          ? 'Vos cotes sont bloquées par l’établissement. Voyez les points à régler en haut du dossier.'
          : 'Seules les cotes déjà publiées apparaissent.'),
      if (semesters.isEmpty) card('Aucun cours inscrit.'),
      for (final semester in semesters)
        Card(
            child: ExpansionTile(
                title: Text(
                    semester == null ? 'Autres cours' : 'Semestre $semester'),
                children: [
              for (final course
                  in academics.courses.where((c) => c.semester == semester))
                ListTile(
                    title: Text(course.title),
                    subtitle: Text([
                      if (course.credits != null)
                        '${plainNumber(course.credits!)} crédits',
                      studentStateLabel(course.state)
                    ].join(' · ')),
                    trailing: course.percent == null
                        ? null
                        : Text('${plainNumber(course.percent! / 5)} / 20',
                            style: Theme.of(context).textTheme.titleMedium))
            ])),
    ];
  }

  List<Widget> _finance(OverviewFinance finance) => [
        if (finance.balances == null)
          card(finance.upToDate
              ? 'Les frais sont en ordre. Les montants sont réservés aux finances.'
              : 'Un paiement est en retard. Les montants sont réservés aux finances.')
        else if (finance.balances!.isEmpty)
          card('Aucun frais enregistré.')
        else
          for (final b in finance.balances!)
            Card(
                child: ListTile(
                    title: Text(
                        'Reste à payer : ${financeAmount(b.remaining, b.currency)}'),
                    subtitle: Text([
                      'Payé ${financeAmount(b.paid, b.currency)} sur ${financeAmount(b.charged, b.currency)}',
                      if (b.overdue > 0)
                        'En retard : ${financeAmount(b.overdue, b.currency)}'
                    ].join('\n')))),
      ];

  List<Widget> _requests(StudentOverview board) => [
        section('Demandes', Icons.inbox_outlined),
        ..._lines(board.requests ?? const [], 'Aucune demande',
            (line) => line.title ?? 'Demande'),
        section('Documents délivrés', Icons.verified_outlined),
        ..._lines(board.documents ?? const [], 'Aucun document',
            (line) => line.title ?? 'Document'),
      ];

  List<Widget> _lines(List<OverviewLine> lines, String empty,
          String Function(OverviewLine) label) =>
      [
        if (lines.isEmpty) card(empty),
        for (final line in lines)
          Card(
              child: ListTile(
                  title: Text(label(line)),
                  subtitle: Text([
                    shortDate(line.at),
                    if (line.state != null) studentStateLabel(line.state!)
                  ].join(' · ')))),
      ];
}

class _Header extends StatelessWidget {
  const _Header(this.board);
  final StudentOverview board;
  @override
  Widget build(BuildContext context) {
    final student = board.student, active = student.state == 'active';
    return PremiumPanel(
        emphasis: true,
        child: Row(children: [
          CircleAvatar(radius: 30, child: Text(student.initials)),
          const SizedBox(width: 14),
          Expanded(
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                Text(student.name,
                    style: Theme.of(context).textTheme.titleLarge),
                Text([
                  student.matricule,
                  if (student.cohort != null) student.cohort!
                ].join(' · ')),
                const SizedBox(height: 8),
                StatusPill(
                    icon: active
                        ? Icons.check_circle_outline
                        : Icons.pause_circle_outline,
                    label: studentStateLabel(student.state),
                    tone:
                        active ? EduNovaColors.success : EduNovaColors.danger),
              ])),
        ]));
  }
}

class _Attention extends StatelessWidget {
  const _Attention(this.points);
  final List<AttentionPoint> points;
  @override
  Widget build(BuildContext context) => points.isEmpty
      ? const Card(
          child: ListTile(
              leading: Icon(Icons.verified_outlined,
                  color: EduNovaColors.success),
              title: Text('Rien à régler'),
              subtitle: Text('Le dossier est en ordre.')))
      : Column(children: [
          for (final point in points)
            Card(
                child: ListTile(
                    leading: Icon(
                        point.blocking
                            ? Icons.block_rounded
                            : Icons.info_outline_rounded,
                        color: point.blocking
                            ? EduNovaColors.danger
                            : EduNovaColors.accent),
                    title: Text([
                      if (point.code == 'placed')
                        point.label ?? 'Blocage posé par le personnel'
                      else
                        attentionText(point.code).title,
                      if (point.dueOn != null)
                        'avant le ${shortDate(point.dueOn!)}'
                    ].join(' ')),
                    subtitle: Text(point.blocks.isEmpty
                        ? attentionText(point.code).effect
                        : 'Bloque : ${point.blocks.map(blockedLabel).join(', ')}.')))
        ]);
}

class _Fact extends StatelessWidget {
  const _Fact(this.icon, this.label, this.value, {this.progress});
  final IconData icon;
  final String label, value;
  final double? progress;
  @override
  Widget build(BuildContext context) => PremiumPanel(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Icon(icon, size: 18, color: Theme.of(context).colorScheme.primary),
          const SizedBox(width: 8),
          Expanded(child: Text(label)),
        ]),
        const SizedBox(height: 6),
        Text(value, style: Theme.of(context).textTheme.titleLarge),
        if (progress != null) ...[
          const SizedBox(height: 8),
          LinearProgressIndicator(value: progress),
        ],
      ]));
}
