import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import '../../../core/di/providers.dart';
import '../../campus/domain/campus_workspace.dart';
import '../../campus/presentation/campus_workspace_providers.dart';
import '../../identity/infrastructure/secure_session_store.dart';
import '../application/teaching_ports.dart';
import '../domain/teaching_models.dart';
import '../infrastructure/api_teaching.dart';
import 'secure_board.dart' show backToWorkspace, pedagogicalStaff, spaced;

final _apiProvider = Provider<ApiTeaching>((ref) => ApiTeaching(
    ref.watch(apiClientProvider), ref.watch(identityRepositoryProvider)));
final teachingReadProvider =
    Provider<TeachingReadPort>((ref) => ref.watch(_apiProvider));
final teachingCommandProvider =
    Provider<TeachingCommandPort>((ref) => ref.watch(_apiProvider));

bool _admin(CampusWorkspaceRole role) => const {
      CampusWorkspaceRole.owner,
      CampusWorkspaceRole.rector,
      CampusWorkspaceRole.admin,
      CampusWorkspaceRole.academicAdmin,
      CampusWorkspaceRole.facultyAdmin,
    }.contains(role);

/// Whoever staffs the courses or links them to the programme.
bool _teachingStaff(CampusWorkspace w) =>
    w.role != CampusWorkspaceRole.student &&
    (w.permissions == null
        ? _admin(w.role)
        : w.may('courses.teachers') || w.may('courses.link'));

String _label(String state) => switch (state) {
      'draft' => 'Brouillon',
      'published' => 'Publié',
      'archived' => 'Archivé',
      'planned' => 'Planifié',
      'completed' => 'Terminé',
      'cancelled' => 'Annulé',
      'approved' => 'Approuvé',
      'superseded' => 'Remplacé',
      'taught' => 'Enseigné',
      'in_progress' => 'En cours',
      'skipped' => 'Reporté',
      _ => 'État inconnu',
    };
String _error(Object e) => e is TeachingFailure
    ? switch (e.code) {
        'network' =>
          'Connexion indisponible. Aucun changement confirmé. Actualisez avant de réessayer.',
        'forbidden' => 'Vos autorisations ne permettent plus cette opération.',
        'conflict' => 'Les données ont changé. Actualisez avant de continuer.',
        _ => 'Opération refusée. Vérifiez les données et les prérequis.',
      }
    : 'Impossible de vérifier les données. Reconnectez-vous ou actualisez.';

class TeachingPage extends ConsumerStatefulWidget {
  const TeachingPage({super.key, required this.institutionId, this.offeringId});
  final String institutionId;
  final String? offeringId;
  @override
  ConsumerState<TeachingPage> createState() => _TeachingPageState();
}

class _TeachingPageState extends ConsumerState<TeachingPage>
    with WidgetsBindingObserver {
  CampusWorkspace? _workspace;
  List<TeachingOffering>? _offerings;
  TeachingBoard? _board;
  TeachingCatalog? _catalog;
  bool _loading = true, _saving = false;
  String? _message;
  int _generation = 0;
  String get _i => widget.institutionId;
  String get _o => widget.offeringId!;
  TeachingCommandPort get _commands => ref.read(teachingCommandProvider);

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _reload();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _generation++;
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (!mounted) return;
    if (state == AppLifecycleState.resumed) {
      _reload();
    } else if (state == AppLifecycleState.paused ||
        state == AppLifecycleState.detached ||
        state == AppLifecycleState.hidden) {
      _generation++;
      setState(() {
        _workspace = null;
        _offerings = null;
        _catalog = null;
        _board = null;
        _loading = true;
      });
    }
  }

  Future<void> _reload({String? message}) async {
    if (!mounted) return;
    final generation = ++_generation;
    setState(() {
      _loading = true;
      _workspace = null;
      _offerings = null;
      _catalog = null;
      _board = null;
      _message = message;
    });
    try {
      final workspace = await ref.read(campusWorkspaceQueryProvider)(_i);
      if (!CampusWorkspacePolicy.actions(workspace)
          .contains(CampusWorkspaceAction.teachingManagement)) {
        throw const TeachingFailure('forbidden');
      }
      final reader = ref.read(teachingReadProvider);
      final admin = _teachingStaff(workspace);
      final offerings =
          widget.offeringId == null ? await reader.offerings(_i) : null;
      final catalog =
          widget.offeringId == null &&
                  workspace.role != CampusWorkspaceRole.student &&
                  (workspace.permissions?.contains('courses.catalogue') ??
                      _admin(workspace.role))
              ? await reader.catalog(_i)
              : null;
      final board = widget.offeringId == null
          ? null
          : await reader.board(_i, _o, administrator: admin);
      if (!mounted || generation != _generation) return;
      final after = await ref.read(campusWorkspaceQueryProvider)(_i);
      if (!workspace.sameAuthorization(after)) {
        throw const TeachingFailure('forbidden');
      }
      if (!mounted || generation != _generation) return;
      setState(() {
        _workspace = workspace;
        _offerings = offerings;
        _catalog = catalog;
        _board = board;
        _loading = false;
      });
    } catch (e) {
      if (!mounted || generation != _generation) return;
      setState(() {
        _loading = false;
        _message = _error(e);
      });
    }
  }

  Future<void> _perform(Future<void> Function() write) async {
    if (_saving || _workspace == null) return;
    final captured = _workspace!;
    setState(() => _saving = true);
    String message;
    try {
      final current = await ref.read(campusWorkspaceQueryProvider)(_i);
      if (!captured.sameAuthorization(current) ||
          captured.sessionRevision != SecureSessionStore.sessionRevision) {
        throw const TeachingFailure('forbidden');
      }
      await write();
      message = 'Enregistré par le serveur.';
    } catch (e) {
      message = _error(e);
    }
    if (!mounted) return;
    setState(() => _saving = false);
    await _reload(message: message);
  }

  Future<List<String>?> _fields(String title, List<String> labels,
          {List<String>? initial}) =>
      showDialog<List<String>>(
        context: context,
        builder: (_) =>
            _TeachingFormDialog(title: title, labels: labels, initial: initial),
      );

  Future<bool> _confirm(String text) async =>
      await showDialog<bool>(
          context: context,
          builder: (ctx) => AlertDialog(
                  title: const Text('Confirmation'),
                  content: Text(text),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(ctx, false),
                        child: const Text('Annuler')),
                    FilledButton(
                        onPressed: () => Navigator.pop(ctx, true),
                        child: const Text('Confirmer')),
                  ])) ??
      false;

  Future<String?> _pick(String title, List<TeachingChoice> choices) =>
      showDialog<String>(
          context: context,
          builder: (ctx) => SimpleDialog(title: Text(title), children: [
                for (final c in choices)
                  SimpleDialogOption(
                      onPressed: () => Navigator.pop(ctx, c.id),
                      child: Text(c.label)),
              ]));
  void _invalid(String text) =>
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

  Future<void> _createCourse() async {
    final a = await _fields('Nouveau cours', ['Code du cours', 'Intitulé']);
    if (a == null || !mounted) return;
    if (a.any((s) => s.isEmpty)) {
      _invalid('Renseignez le code et l’intitulé.');
      return;
    }
    await _perform(() => _commands.createCourse(_i, a[0], a[1]));
  }

  Future<void> _createOffering(TeachingCatalog catalog) async {
    if (catalog.courses.isEmpty ||
        catalog.cohorts.isEmpty ||
        catalog.periods.isEmpty) {
      _invalid('Il faut un cours, une promotion et une période actives.');
      return;
    }
    final course = await _pick('Choisir un cours', catalog.courses);
    if (course == null || !mounted) return;
    final cohort = await _pick('Choisir une promotion', catalog.cohorts);
    if (cohort == null || !mounted) return;
    final period = await _pick('Choisir une période', catalog.periods);
    if (period == null || !mounted) return;
    final a = await _fields(
        'Nouvelle offre', ['Intitulé de la classe de cours'],
        initial: [catalog.courses.firstWhere((x) => x.id == course).label]);
    if (a == null || !mounted) return;
    if (a[0].isEmpty) {
      _invalid('Renseignez un intitulé.');
      return;
    }
    await _perform(
        () => _commands.createOffering(_i, course, cohort, period, a[0]));
  }

  Future<void> _plan() async {
    final a = await _fields('Planifier une séance',
        ['Sujet', 'Début (AAAA-MM-JJ HH:mm)', 'Fin (AAAA-MM-JJ HH:mm)']);
    if (a == null || !mounted) return;
    final start = DateTime.tryParse(a[1]), end = DateTime.tryParse(a[2]);
    if (a[0].isEmpty || start == null || end == null || !end.isAfter(start)) {
      _invalid('Renseignez le sujet et deux dates horaires valides.');
      return;
    }
    await _perform(() => _commands.plan(_i, _o, a[0], start, end));
  }

  Widget _heading(String text, IconData icon) => Padding(
      padding: const EdgeInsets.only(top: 20, bottom: 10),
      child: Row(children: [
        Icon(icon, color: Theme.of(context).colorScheme.primary),
        const SizedBox(width: 10),
        Expanded(
            child: Text(text, style: Theme.of(context).textTheme.titleLarge))
      ]));
  Widget _tile(IconData icon, String title, String subtitle,
          {VoidCallback? onTap, Widget? trailing}) =>
      Card(
          child: ListTile(
              leading: Icon(icon),
              title: Text(title),
              subtitle: Text(subtitle),
              onTap: _saving ? null : onTap,
              trailing: trailing ??
                  (onTap == null ? null : const Icon(Icons.chevron_right))));
  Widget _action(IconData icon, String title, VoidCallback onTap,
          {String? needs}) =>
      needs != null && _workspace?.can(needs) == false
          ? const SizedBox.shrink()
          : FilledButton.tonalIcon(
          onPressed: _saving ? null : onTap,
          icon: Icon(icon),
          label: Text(title));
  Widget _notice(String text) => Card(
      child: Padding(padding: const EdgeInsets.all(16), child: Text(text)));

  @override
  Widget build(BuildContext context) {
    final w = _workspace;
    final valid =
        w != null && w.sessionRevision == SecureSessionStore.sessionRevision;
    return Scaffold(
        appBar: AppBar(
            leading: backToWorkspace(context, _i),
            title: Text(widget.offeringId == null
                ? 'Pédagogie universitaire'
                : 'Enseignement'),
            actions: [
              IconButton(
                  tooltip: 'Actualiser',
                  onPressed: _saving ? null : _reload,
                  icon: const Icon(Icons.refresh))
            ]),
        body: SafeArea(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : !valid
                    ? Center(
                        child: Padding(
                            padding: const EdgeInsets.all(24),
                            child: Column(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  const Icon(Icons.cloud_off, size: 48),
                                  Text(_message ?? 'Accès à vérifier.'),
                                  FilledButton(
                                      onPressed: _reload,
                                      child: const Text('Réessayer')),
                                ])))
                    : Center(
                        child: ConstrainedBox(
                            constraints: const BoxConstraints(maxWidth: 920),
                            child: ListView(
                                padding: const EdgeInsets.all(16),
                                children: [
                                  Text(w.institutionName,
                                      style: Theme.of(context)
                                          .textTheme
                                          .headlineSmall),
                                  const SizedBox(height: 12),
                                  if (_saving) const LinearProgressIndicator(),
                                  if (_message != null) _notice(_message!),
                                  if (_board == null)
                                    ...spaced(_list(w))
                                  else
                                    ...spaced(_detail(w, _board!)),
                                  const SizedBox(height: 24),
                                ])))));
  }

  List<Widget> _list(CampusWorkspace w) => [
        _heading('Cours et promotions', Icons.school_outlined),
        if (_catalog != null)
          Wrap(spacing: 8, runSpacing: 8, children: [
            _action(needs: 'courses.create',Icons.add, 'Nouveau cours', _createCourse),
            _action(needs: 'courses.open',Icons.groups_outlined, 'Nouvelle offre',
                () => _createOffering(_catalog!)),
          ]),
        if (_offerings!.isEmpty)
          _notice('Aucun cours disponible pour votre rôle et votre périmètre.'),
        for (final o in _offerings!)
          _tile(Icons.menu_book_outlined, o.label, _label(o.state),
              onTap: () => context.push(
                  '/campus/pedagogy/${Uri.encodeComponent(_i)}/${Uri.encodeComponent(o.id)}')),
      ];
  List<Widget> _detail(CampusWorkspace w, TeachingBoard b) {
    final admin = _teachingStaff(w),
        teacher = w.role == CampusWorkspaceRole.teacher,
        write = w.role != CampusWorkspaceRole.student;
    return [
      _heading(b.offering.label, Icons.menu_book),
      Text(_label(b.offering.state)),
      if (admin) ...[
        _heading('Préparation officielle', Icons.fact_check_outlined),
        _tile(
            Icons.account_tree_outlined,
            'Rattachement au programme',
            b.binding == null
                ? 'Non rattaché'
                : 'Rattaché au programme publié'),
        if (b.binding == null && b.curriculumCourses.isNotEmpty)
          _action(needs: 'courses.link',Icons.link, 'Choisir l’UE du programme', () async {
            final c = await _pick('Choisir l’UE', b.curriculumCourses);
            if (c != null && mounted) {
              await _perform(() => _commands.bind(_i, _o, c));
            }
          }),
        if (b.binding == null && b.curriculumCourses.isEmpty)
          _notice(
              'Aucun programme publié compatible. Vérifiez l’organisation académique.'),
        _heading('Enseignants', Icons.people_outline),
        for (final t
            in b.eligibleTeachers.where((t) => b.activeTeachers.contains(t.id)))
          _tile(Icons.person_outline, t.label, 'Enseignant affecté'),
        if (b.eligibleTeachers.any((t) => !b.activeTeachers.contains(t.id)))
          _action(needs: 'courses.teachers',Icons.person_add_alt_1, 'Affecter un enseignant', () async {
            final t = await _pick(
                'Enseignant actif',
                b.eligibleTeachers
                    .where((t) => !b.activeTeachers.contains(t.id))
                    .toList());
            if (t != null && mounted) {
              await _perform(() => _commands.assign(_i, _o, t));
            }
          }),
        if (b.offering.draft &&
            b.binding != null &&
            b.activeTeachers.isNotEmpty)
          _action(needs: 'courses.publish',Icons.publish, 'Publier le cours', () async {
            if (await _confirm('Rendre le cours accessible à la promotion ?') &&
                mounted) {
              await _perform(() => _commands.publish(_i, b.offering));
            }
          }),
      ],
      if (b.offering.published &&
          (w.role == CampusWorkspaceRole.student ||
              (w.permissions?.contains('marks.view') ??
                  pedagogicalStaff(w.role))))
        _tile(Icons.assessment_outlined, 'Évaluations et notes',
            'Carnet, examens et résultats selon le rôle',
            onTap: () => context.push(
                '/campus/pedagogy/${Uri.encodeComponent(_i)}/${Uri.encodeComponent(_o)}/assessments')),
      _heading('Horaires et séances', Icons.calendar_month_outlined),
      if (write && b.offering.published)
        _action(needs: 'courses.sessions',Icons.event_available, 'Planifier une séance', _plan),
      if (b.lessons.isEmpty) _notice('Aucune séance planifiée.'),
      for (final lesson in b.lessons)
        Card(
            child: Padding(
                padding: const EdgeInsets.all(12),
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      ListTile(
                          contentPadding: EdgeInsets.zero,
                          leading: const Icon(Icons.schedule),
                          title: Text(lesson.title),
                          subtitle: Text(
                              '${MaterialLocalizations.of(context).formatMediumDate(lesson.starts.toLocal())}  ${TimeOfDay.fromDateTime(lesson.starts.toLocal()).format(context)} – ${TimeOfDay.fromDateTime(lesson.ends.toLocal()).format(context)}\n${_label(lesson.state)}')),
                      if (lesson.summary.isNotEmpty) Text(lesson.summary),
                      if (lesson.state != 'cancelled' &&
                          (w.role == CampusWorkspaceRole.student ||
                              (w.permissions?.contains('attendance.view') ??
                                  pedagogicalStaff(w.role))))
                        _action(
                            Icons.fact_check_outlined,
                            'Présences',
                            () => context.push(
                                '/campus/pedagogy/${Uri.encodeComponent(_i)}/attendance/${Uri.encodeComponent(lesson.id)}')),
                      if (write && lesson.planned)
                        Wrap(spacing: 8, runSpacing: 8, children: [
                          _action(needs: 'courses.logbook',Icons.check_circle_outline, 'Terminer',
                              () async {
                            final a = await _fields(
                                'Compte rendu', ['Résumé de la séance']);
                            if (a != null && mounted && a[0].isNotEmpty) {
                              await _perform(
                                  () => _commands.complete(_i, lesson, a[0]));
                            }
                          }),
                          if (w.can('courses.sessions'))
                          TextButton(
                              onPressed: _saving
                                  ? null
                                  : () async {
                                      if (await _confirm(
                                              'Annuler cette séance ?') &&
                                          mounted) {
                                        await _perform(
                                            () => _commands.cancel(_i, lesson));
                                      }
                                    },
                              child: const Text('Annuler la séance')),
                        ]),
                    ]))),
      _heading('Plan du cours', Icons.list_alt_outlined),
      if (write)
        _action(needs: 'courses.syllabus',Icons.add, 'Créer un plan', () async {
          final a = await _fields('Plan du cours', ['Titre', 'Présentation']);
          if (a != null && mounted && a[0].isNotEmpty) {
            await _perform(() => _commands.createSyllabus(_i, _o, a[0], a[1]));
          }
        }),
      if (b.syllabi.isEmpty) _notice('Aucun plan disponible.'),
      for (final s in b.syllabi)
        Card(
            child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(s.title,
                          style: Theme.of(context).textTheme.titleMedium),
                      Text(_label(s.state)),
                      if (s.overview.isNotEmpty) Text(s.overview),
                      for (final t in s.topics)
                        ListTile(
                            contentPadding: EdgeInsets.zero,
                            leading: const Icon(Icons.topic_outlined),
                            title: Text(t.title),
                            subtitle: Text(
                                '${t.description}\n${t.minutes} min • ${_label(t.state)}'),
                            trailing: write && s.approved && w.can('courses.progress')
                                ? PopupMenuButton<String>(
                                    tooltip: 'Progression',
                                    onSelected: (value) => _perform(
                                        () => _commands.progress(_i, t, value)),
                                    itemBuilder: (_) => [
                                          for (final state in [
                                            'planned',
                                            'in_progress',
                                            'taught',
                                            'skipped'
                                          ])
                                            PopupMenuItem(
                                                value: state,
                                                child: Text(_label(state)))
                                        ])
                                : null),
                      if (write && s.draft)
                        Wrap(spacing: 8, runSpacing: 8, children: [
                          _action(needs: 'courses.syllabus',Icons.add, 'Ajouter un chapitre', () async {
                            final a = await _fields('Chapitre',
                                ['Titre', 'Description', 'Durée (minutes)'],
                                initial: ['', '', '60']);
                            if (a == null || !mounted) return;
                            final n = int.tryParse(a[2]);
                            if (a[0].isEmpty || n == null || n < 0) {
                              _invalid('Titre et durée valides requis.');
                              return;
                            }
                            await _perform(
                                () => _commands.addTopic(_i, s, a[0], a[1], n));
                          }),
                          if (s.topics.isNotEmpty)
                            _action(needs: 'courses.syllabus_approve',
                                Icons.verified_outlined, 'Approuver le plan',
                                () async {
                              if (await _confirm(
                                      'Approuver cette version du plan ?') &&
                                  mounted) {
                                await _perform(() => _commands.approve(_i, s));
                              }
                            }),
                        ]),
                    ]))),
      if (teacher || w.role == CampusWorkspaceRole.student)
        _tile(Icons.assignment_outlined, 'Documents et TP',
            'Ouvrir les activités du cours',
            onTap: () => context.push(
                '/campus/courses/${Uri.encodeComponent(_i)}/${Uri.encodeComponent(_o)}')),
    ];
  }
}

/// Controllers live until the dialog route has actually unmounted, including
/// its exit animation.
class _TeachingFormDialog extends StatefulWidget {
  const _TeachingFormDialog(
      {required this.title, required this.labels, this.initial});
  final String title;
  final List<String> labels;
  final List<String>? initial;
  @override
  State<_TeachingFormDialog> createState() => _TeachingFormDialogState();
}

class _TeachingFormDialogState extends State<_TeachingFormDialog> {
  late final controllers = List.generate(widget.labels.length,
      (i) => TextEditingController(text: widget.initial?[i]));
  @override
  void dispose() {
    for (final controller in controllers) {
      controller.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
        title: Text(widget.title),
        content: SizedBox(
            width: 420,
            child: SingleChildScrollView(
                child: Column(mainAxisSize: MainAxisSize.min, children: [
              for (var i = 0; i < widget.labels.length; i++)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 8),
                  child: TextField(
                      controller: controllers[i],
                      decoration: InputDecoration(
                          labelText: widget.labels[i],
                          border: const OutlineInputBorder())),
                ),
            ]))),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context),
              child: const Text('Annuler')),
          FilledButton(
              onPressed: () => Navigator.pop(
                  context, controllers.map((c) => c.text.trim()).toList()),
              child: const Text('Valider')),
        ],
      );
}
