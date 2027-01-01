import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/di/providers.dart';
import '../../../core/theme/tokens.dart';
import '../../../shared/presentation/widgets/premium_surface.dart';
import '../../campus/domain/campus_workspace.dart';
import '../application/daily_work_ports.dart';
import '../domain/daily_work.dart';
import '../infrastructure/api_daily_work.dart';
import 'daily_work_labels.dart';
import 'faculty_work.dart';
import 'leadership_work.dart';
import 'learning_work.dart';
import 'money_work.dart';
import 'teaching_work.dart';

final _api = Provider<ApiDailyWork>((ref) => ApiDailyWork(
    ref.watch(apiClientProvider), ref.watch(identityRepositoryProvider)));
final dailyWorkReadProvider =
    Provider<DailyWorkReadPort>((ref) => ref.watch(_api));
final helpDeskCommandProvider =
    Provider<HelpDeskCommandPort>((ref) => ref.watch(_api));

/// First thing on the workspace: what waits, and one tap to go and do it.
class TodayPanel extends ConsumerStatefulWidget {
  const TodayPanel({super.key, required this.workspace});
  final CampusWorkspace workspace;

  static bool concerns(CampusWorkspace workspace) =>
      workspace.permissions != null &&
      (workspace.role == CampusWorkspaceRole.student ||
          workspace.permissions!.any(DayOfWork.permissions.contains));

  @override
  ConsumerState<TodayPanel> createState() => _TodayPanelState();
}

class _TodayPanelState extends ConsumerState<TodayPanel> {
  DayOfWork? _day;
  bool _failed = false;

  /// Those who lead start from the figures; the others from their own work.
  late bool _glance = const {
    CampusWorkspaceRole.owner,
    CampusWorkspaceRole.rector,
    CampusWorkspaceRole.admin,
    CampusWorkspaceRole.auditor
  }.contains(_workspace.role);
  int _generation = 0;
  CampusWorkspace get _workspace => widget.workspace;
  String get _id => _workspace.institutionId;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(TodayPanel old) {
    super.didUpdateWidget(old);
    if (!old.workspace.sameAuthorization(_workspace)) {
      _day = null;
      _load();
    }
  }

  Future<void> _load() async {
    final generation = ++_generation;
    DayOfWork? day;
    try {
      day = await ref.read(dailyWorkReadProvider).today(_id);
    } catch (_) {
      day = null;
    }
    if (!mounted || generation != _generation) return;
    setState(() {
      _day = day;
      _failed = day == null;
    });
  }

  Future<void> _go(String path) async {
    await context.push<void>(path);
    if (mounted) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final day = _day;
    final name = ref.watch(authSessionProvider).valueOrNull?.displayName;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text(
          [
            'Bonjour',
            if (name != null && name.isNotEmpty) ' $name',
            _workspace.role == CampusWorkspaceRole.student
                ? ', voici votre journée'
                : ', voici le travail du jour'
          ].join(),
          style: Theme.of(context)
              .textTheme
              .headlineSmall
              ?.copyWith(fontWeight: FontWeight.w800)),
      const SizedBox(height: 16),
      if (day != null)
        ..._content(day)
      else if (_failed)
        Card(
            child: ListTile(
                leading: const Icon(Icons.cloud_off_outlined),
                title: const Text('Le travail du jour n’a pas pu être chargé.'),
                trailing: TextButton(
                    onPressed: _load, child: const Text('Recharger'))))
      else
        const LinearProgressIndicator(),
    ]);
  }

  List<Widget> _content(DayOfWork day) {
    final teaching = day.teaching;
    final mine = teaching == null
        ? null
        : TeachingWorkLines(teaching, _id, DateTime.now());
    if (day.isEmpty) {
      return const [
        EmptyStateCard(
            icon: Icons.check_circle_outline,
            title: 'Rien ne vous attend',
            message: 'Votre travail du jour apparaîtra ici.')
      ];
    }
    if (day.learning != null) {
      return _learning(LearningWorkLines(day.learning!, _id, DateTime.now()));
    }
    if (day.overview == null) return _details(day, mine);
    return [
      Wrap(spacing: 8, runSpacing: 8, children: [
        for (final (glance, label) in const [
          (true, 'Vue d’ensemble'),
          (false, 'Détail du travail')
        ])
          ChoiceChip(
              label: Text(label),
              selected: _glance == glance,
              onSelected: (_) => setState(() => _glance = glance)),
      ]),
      const SizedBox(height: 16),
      if (_glance)
        ..._leadership(LeadershipWorkLines(day, _id))
      else
        ..._details(day, mine),
    ];
  }

  List<Widget> _leadership(LeadershipWorkLines view) => [
        LayoutBuilder(builder: (context, box) {
          final large = MediaQuery.textScalerOf(context).scale(1) > 1.4;
          final columns = large || box.maxWidth < 620
              ? 1
              : box.maxWidth >= 900
                  ? view.figures.length.clamp(1, 4)
                  : 2;
          final width = (box.maxWidth - 12 * (columns - 1)) / columns;
          return Wrap(spacing: 12, runSpacing: 12, children: [
            for (final figure in view.figures)
              SizedBox(width: width, child: _Figure(figure))
          ]);
        }),
        _section(
            'Ce qui bloque',
            view.stuck.isEmpty
                ? const [
                    ListTile(
                        leading: Icon(Icons.check_circle_outline,
                            color: EduNovaColors.success),
                        title: Text('Rien ne bloque aujourd’hui.'))
                  ]
                : view.stuck.map(_line).toList()),
        const SizedBox(height: 8),
      ];

  List<Widget> _details(DayOfWork day, TeachingWorkLines? mine) {
    final requests = day.requests, followUp = day.followUp;
    final registrations = day.registrations;
    return [
      if (mine != null) ...[
        _section(
            'Vos prochains cours',
            mine.lessons.isEmpty
                ? const [
                    ListTile(title: Text('Aucun cours prévu dans les 7 jours.'))
                  ]
                : mine.lessons.map(_line).toList()),
        _section(
            'À faire dans vos cours',
            mine.toDo.isEmpty
                ? const [
                    ListTile(
                        leading: Icon(Icons.check_circle_outline,
                            color: EduNovaColors.success),
                        title: Text('Tout est à jour.'))
                  ]
                : mine.toDo.map(_line).toList()),
        const SizedBox(height: 20),
      ],
      if (day.courses != null || day.juries != null)
        ..._faculty(FacultyWorkLines(day, _id)),
      if (day.money != null)
        ..._money(MoneyWorkLines(day.money!, _id, DateTime.now())),
      _tiles(day),
      if (requests != null && requests.items.isNotEmpty)
        _section('Demandes au guichet', [
          for (final request in requests.items)
            ListTile(
                title: Text(request.student?.name ?? 'Étudiant'),
                subtitle: Text(
                    '${requestKindLabel(request.kind)} · ${requestStepLabel(request.step)}'
                    '${waitingLabel(request.createdAt, DateTime.now())}'),
                trailing: const Icon(Icons.chevron_right_rounded),
                onTap: () => _go('/campus/help-desk/$_id')),
        ]),
      if (followUp != null && followUp.items.isNotEmpty)
        _section('Étudiants à contacter', [
          for (final item in followUp.items)
            ListTile(
                leading: Icon(
                    item.urgent
                        ? Icons.priority_high_rounded
                        : Icons.call_outlined,
                    color: item.urgent ? EduNovaColors.danger : null),
                title: Text(item.student.name),
                subtitle: Text(
                    '${contactReasonLabel(item.category)} : ${item.reason}',
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis),
                trailing: _workspace.may('student.open')
                    ? const Icon(Icons.chevron_right_rounded)
                    : null,
                onTap: _workspace.may('student.open')
                    ? () => _go(
                        '/campus/student-search/$_id/student/${item.student.id}')
                    : null),
        ]),
      if (registrations != null && registrations.cohorts.isNotEmpty)
        _section('Inscriptions par promotion', [
          for (final cohort in registrations.cohorts)
            ListTile(
                title: Text(cohort.name),
                subtitle: Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: LinearProgressIndicator(value: cohort.ratio)),
                trailing: Text('${cohort.registered} sur ${cohort.students}')),
        ]),
      const SizedBox(height: 8),
    ];
  }

  List<Widget> _learning(LearningWorkLines day) => [
        if (day.attention.isNotEmpty)
          _section('À régler', day.attention.map(_line).toList()),
        _section(
            'Travaux à remettre',
            day.works.isEmpty
                ? const [
                    ListTile(
                        leading: Icon(Icons.check_circle_outline,
                            color: EduNovaColors.success),
                        title: Text('Tout est remis.'))
                  ]
                : day.works.map(_line).toList()),
        _section(
            'Vos prochains cours',
            day.lessons.isEmpty
                ? const [
                    ListTile(title: Text('Aucun cours prévu dans les 7 jours.'))
                  ]
                : day.lessons.map(_line).toList()),
        if (day.exams.isNotEmpty)
          _section('Vos prochains examens', day.exams.map(_line).toList()),
        if (day.results.isNotEmpty)
          _section('Nouvelles cotes', day.results.map(_line).toList()),
        const SizedBox(height: 8),
      ];

  List<Widget> _faculty(FacultyWorkLines faculty) {
    final juries = faculty.juries, courses = faculty.courses;
    return [
      if (juries.isNotEmpty)
        _section('Jurys en cours', juries.map(_line).toList()),
      for (final group in courses)
        _section('${group.title} (${group.count})', [
          ...group.lines.map(_line),
          if (group.count > group.lines.length)
            ListTile(
                title: const Text('Voir tous les cours'),
                trailing: const Icon(Icons.chevron_right_rounded),
                onTap: () => _go('/campus/pedagogy/$_id')),
        ]),
      if (juries.isEmpty && courses.isEmpty)
        _section('Cours et jurys', const [
          ListTile(
              leading: Icon(Icons.check_circle_outline,
                  color: EduNovaColors.success),
              title: Text('Rien à relancer.'))
        ]),
      const SizedBox(height: 20),
    ];
  }

  List<Widget> _money(MoneyWorkLines money) => [
        if (money.drawer.isNotEmpty)
          _section('Votre caisse', money.drawer.map(_line).toList()),
        if (money.toCheck.isNotEmpty)
          _section('À vérifier aux finances', money.toCheck.map(_line).toList()),
        _section(
            'Frais en retard',
            money.totals.isEmpty
                ? const [
                    ListTile(
                        leading: Icon(Icons.check_circle_outline,
                            color: EduNovaColors.success),
                        title: Text('Aucun paiement en retard.'))
                  ]
                : [
                    for (final total in money.totals)
                      ListTile(
                          leading: const Icon(Icons.payments_outlined),
                          title: Text(total.title),
                          subtitle: Text(total.detail)),
                    ...money.late.map(_line),
                    if (money.work.lateStudents > money.work.late.length)
                      ListTile(
                          title: Text(
                              'Voir les ${money.work.lateStudents} étudiants en retard'),
                          trailing: const Icon(Icons.chevron_right_rounded),
                          onTap: () => _go(
                              '/campus/finance/$_id?section=recouvrement')),
                  ]),
        const SizedBox(height: 20),
      ];

  Widget _line(WorkLine line) => ListTile(
      leading: Icon(line.icon),
      title: Text(line.title),
      subtitle: line.subtitle.isEmpty ? null : Text(line.subtitle),
      trailing: const Icon(Icons.chevron_right_rounded),
      onTap: () => _go(line.path));

  Widget _tiles(DayOfWork day) {
    final admissions = day.admissions, requests = day.requests?.counts;
    final registrations = day.registrations, followUp = day.followUp;
    final tiles = [
      if (admissions != null)
        _Tile(
            Icons.how_to_reg_outlined,
            admissions.toCheck,
            counted(admissions.toCheck, 'candidature à vérifier',
                'candidatures à vérifier'),
            [
              if ((admissions.oldestDays ?? 0) > 0)
                'la plus ancienne attend depuis ${admissions.oldestDays} j',
              if (admissions.toDecide > 0) '${admissions.toDecide} à décider',
            ].join(', '),
            () => _go('/campus/admissions/$_id/queue')),
      if (requests != null)
        _Tile(
            Icons.support_agent_outlined,
            requests.toTreat,
            counted(requests.toTreat, 'demande au guichet',
                'demandes au guichet'),
            [
              if (requests.toPrepare > 0) '${requests.toPrepare} à terminer',
              if (requests.waitingStudent > 0)
                '${requests.waitingStudent} chez l’étudiant',
            ].join(', '),
            () => _go('/campus/help-desk/$_id')),
      if (registrations != null)
        _Tile(
            Icons.assignment_ind_outlined,
            registrations.missing,
            counted(registrations.missing, 'inscription à terminer',
                'inscriptions à terminer'),
            registrations.missing > 0
                ? 'surtout en ${registrations.cohorts.first.name}'
                : '',
            () => _go('/campus/student-records/$_id')),
      if (followUp != null)
        _Tile(
            Icons.call_outlined,
            followUp.students,
            counted(followUp.students, 'étudiant à contacter',
                'étudiants à contacter'),
            '',
            null),
    ];
    // Alone, the people to contact are already counted by their own list.
    if (tiles.isEmpty || tiles.length == 1 && followUp != null) {
      return const SizedBox.shrink();
    }
    return LayoutBuilder(builder: (context, box) {
      final large = MediaQuery.textScalerOf(context).scale(1) > 1.4;
      final columns = box.maxWidth >= 900 && !large
          ? tiles.length
          : box.maxWidth >= 340 && !large
              ? 2
              : 1;
      final width = (box.maxWidth - 12 * (columns - 1)) / columns;
      return Wrap(spacing: 12, runSpacing: 12, children: [
        for (final tile in tiles) SizedBox(width: width, child: tile)
      ]);
    });
  }

  Widget _section(String title, List<Widget> lines) => Padding(
      padding: const EdgeInsets.only(top: 20),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text(title,
            style: Theme.of(context)
                .textTheme
                .titleLarge
                ?.copyWith(fontWeight: FontWeight.w800)),
        const SizedBox(height: 8),
        Card(margin: EdgeInsets.zero, child: Column(children: lines)),
      ]));
}

class _Figure extends StatelessWidget {
  const _Figure(this.figure);
  final KeyFigure figure;
  @override
  Widget build(BuildContext context) => PremiumPanel(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Icon(figure.icon, color: Theme.of(context).colorScheme.primary),
        const SizedBox(height: 8),
        Text(figure.value,
            style: Theme.of(context)
                .textTheme
                .headlineSmall
                ?.copyWith(fontWeight: FontWeight.w800)),
        Text(figure.label),
        if (figure.ratio != null)
          Padding(
              padding: const EdgeInsets.symmetric(vertical: 8),
              child: LinearProgressIndicator(value: figure.ratio)),
        if (figure.detail.isNotEmpty)
          Text(figure.detail, style: Theme.of(context).textTheme.bodySmall),
      ]));
}

class _Tile extends StatelessWidget {
  const _Tile(this.icon, this.count, this.label, this.detail, this.onTap);
  final IconData icon;
  final int count;
  final String label, detail;
  final VoidCallback? onTap;
  @override
  Widget build(BuildContext context) => InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(EduNovaRadius.lg),
      child: PremiumPanel(
          emphasis: count > 0,
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Icon(count > 0 ? icon : Icons.check_circle_outline,
                color: count > 0
                    ? Theme.of(context).colorScheme.primary
                    : EduNovaColors.success),
            const SizedBox(height: 8),
            Text('$count',
                style: Theme.of(context)
                    .textTheme
                    .headlineMedium
                    ?.copyWith(fontWeight: FontWeight.w800)),
            Text(label),
            if (detail.isNotEmpty)
              Text(detail, style: Theme.of(context).textTheme.bodySmall),
          ])));
}
