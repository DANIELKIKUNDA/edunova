import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import '../../../core/di/providers.dart';
import '../../campus/domain/campus_workspace.dart';
import '../../campus/presentation/campus_workspace_providers.dart';
import '../../identity/infrastructure/secure_session_store.dart';
import '../application/assessment_ports.dart';
import '../application/teaching_ports.dart';
import '../domain/teaching_models.dart';
import '../infrastructure/api_teaching.dart';

final _assessmentApi = Provider<ApiTeaching>((ref) => ApiTeaching(
    ref.watch(apiClientProvider), ref.watch(identityRepositoryProvider)));
final attendanceReadProvider =
    Provider<AttendanceReadPort>((ref) => ref.watch(_assessmentApi));
final attendanceCommandProvider =
    Provider<AttendanceCommandPort>((ref) => ref.watch(_assessmentApi));
final assessmentReadProvider =
    Provider<AssessmentReadPort>((ref) => ref.watch(_assessmentApi));
final assessmentCommandProvider =
    Provider<AssessmentCommandPort>((ref) => ref.watch(_assessmentApi));

bool pedagogicalStaff(CampusWorkspaceRole role) => const {
      CampusWorkspaceRole.owner,
      CampusWorkspaceRole.rector,
      CampusWorkspaceRole.admin,
      CampusWorkspaceRole.academicAdmin,
      CampusWorkspaceRole.teacher
    }.contains(role);
/// Staff side of a page: the institution's boxes first, the role with an older server.
bool staffFor(CampusWorkspace w, String permission) =>
    w.role != CampusWorkspaceRole.student &&
    (w.permissions?.contains(permission) ?? pedagogicalStaff(w.role));
bool academicOfficer(CampusWorkspaceRole role) =>
    pedagogicalStaff(role) && role != CampusWorkspaceRole.teacher;
String readableState(String value) => switch (value) {
      'draft' => 'Brouillon',
      'open' => 'Ouvert',
      'closed' => 'Clôturé',
      'locked' => 'Verrouillé',
      'published' => 'Publié',
      'archived' => 'Archivé',
      'scheduled' => 'Planifié',
      'cancelled' => 'Annulé',
      'validated' => 'Validé',
      'present' => 'Présent',
      'late' => 'En retard',
      'absent' => 'Absent',
      'justified' => 'Justifié',
      'justified_absence' => 'Absence justifiée',
      'exempt' => 'Dispensé',
      'needs_review' => 'À vérifier',
      'confirmed' => 'Confirmé',
      'rejected' => 'Rejeté',
      'approved' => 'Approuvé',
      'pending' => 'En attente',
      'clear' => 'Sans anomalie',
      'regular' => 'Ordinaire',
      'makeup' => 'Rattrapage',
      'special' => 'Spécial',
      'exam' => 'Examen',
      'test' => 'Interrogation',
      'oral' => 'Oral',
      'practical' => 'Pratique',
      'assignment' => 'Travail',
      'other' => 'Autre',
      _ => value
    };
String boardError(Object error) => error is TeachingFailure
    ? switch (error.code) {
        'network' =>
          'Connexion indisponible. Aucun succès confirmé. Actualisez avant de réessayer.',
        'forbidden' => 'Accès refusé ou autorisation modifiée.',
        'conflict' => 'Les données ont changé. Actualisez avant de continuer.',
        'student_hold' =>
          'Un blocage empêche ce document. Voyez le dossier de l’étudiant.',
        'document_template' =>
          'Aucun modèle publié pour ce document. Demandez à l’administrateur.',
        'degree_required' =>
          'Cet étudiant n’a pas encore de grade au registre. Voyez « Fin de cycle et diplômes ».',
        _ => 'Opération refusée. Vérifiez les prérequis et les valeurs.',
      }
    : 'Impossible de vérifier les données. Actualisez en ligne.';

/// Cards and buttons never touch each other.
List<Widget> spaced(List<Widget> lines) => [
      for (final line in lines) ...[
        line,
        if (line is! SizedBox) const SizedBox(height: 8)
      ]
    ];

/// After a page refresh in a browser there is no history: back to the workspace.
Widget? backToWorkspace(BuildContext context, String institution) =>
    Navigator.of(context).canPop()
        ? null
        : IconButton(
            tooltip: 'Retour à mon espace',
            icon: const Icon(Icons.arrow_back_rounded),
            onPressed: () => context
                .go('/campus/workspace/${Uri.encodeComponent(institution)}'));

/// Every view is loaded from the server, and emptied on lifecycle/network/auth changes.
abstract class SecureBoardState<W extends ConsumerStatefulWidget, T>
    extends ConsumerState<W> with WidgetsBindingObserver {
  String get institution;
  String get title;
  bool allowed(CampusWorkspaceRole role) =>
      pedagogicalStaff(role) || role == CampusWorkspaceRole.student;
  bool allowedIn(CampusWorkspace workspace) =>
      allowed(workspace.role) || workspace.permissions != null;
  Future<T> readBoard(CampusWorkspace workspace);
  List<Widget> content(T board, CampusWorkspace workspace);
  CampusWorkspace? workspace;
  T? board;
  bool busy = false, loading = true;
  String? message;
  int _generation = 0;
  bool get current =>
      mounted &&
      workspace != null &&
      workspace!.sessionRevision == SecureSessionStore.sessionRevision;
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    reload();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _generation++;
    super.dispose();
  }

  void onClear() {}
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (!mounted) return;
    if (state == AppLifecycleState.resumed) {
      reload();
    }
    if (state == AppLifecycleState.paused ||
        state == AppLifecycleState.hidden ||
        state == AppLifecycleState.detached) {
      _generation++;
      onClear();
      setState(() {
        workspace = null;
        board = null;
        loading = true;
      });
    }
  }

  Future<void> reload({String? notice}) async {
    if (!mounted) return;
    final gen = ++_generation;
    onClear();
    setState(() {
      loading = true;
      workspace = null;
      board = null;
      message = notice;
    });
    try {
      final w = await ref.read(campusWorkspaceQueryProvider)(institution);
      if (!allowedIn(w)) throw const TeachingFailure('forbidden');
      final b = await readBoard(w);
      if (!mounted || gen != _generation) return;
      final after = await ref.read(campusWorkspaceQueryProvider)(institution);
      if (!w.sameAuthorization(after) ||
          w.sessionRevision != SecureSessionStore.sessionRevision) {
        throw const TeachingFailure('forbidden');
      }
      if (!mounted || gen != _generation) return;
      setState(() {
        workspace = w;
        board = b;
        loading = false;
      });
    } catch (e) {
      if (mounted && gen == _generation) {
        setState(() {
          message = boardError(e);
          loading = false;
        });
      }
    }
  }

  Future<void> checkAuthorization() async {
    final w = workspace;
    if (!current || w == null) throw const TeachingFailure('forbidden');
    final fresh = await ref.read(campusWorkspaceQueryProvider)(institution);
    if (!w.sameAuthorization(fresh) || !current) {
      throw const TeachingFailure('forbidden');
    }
  }

  Future<void> perform(Future<void> Function() write) async {
    if (busy || !current) return;
    setState(() => busy = true);
    String result;
    try {
      await checkAuthorization();
      await write();
      result = 'Enregistré par le serveur.';
    } catch (e) {
      result = boardError(e);
    }
    if (!mounted) return;
    setState(() => busy = false);
    await reload(notice: result);
  }

  Future<List<String>?> fields(String heading, List<String> labels,
          {List<String>? initial}) =>
      showDialog<List<String>>(
          context: context,
          builder: (_) => BoardFormDialog(
              heading: heading, labels: labels, initial: initial));
  Future<String?> pick(String heading, List<TeachingChoice> choices) =>
      showDialog<String>(
          context: context,
          builder: (ctx) => SimpleDialog(title: Text(heading), children: [
                for (final c in choices)
                  SimpleDialogOption(
                      onPressed: () => Navigator.pop(ctx, c.id),
                      child: Text(c.label))
              ]));
  Future<bool> confirm(String text) async =>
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
                        child: const Text('Confirmer'))
                  ])) ??
      false;
  void invalid(String text) {
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
    }
  }

  Widget section(String label, IconData icon) => Padding(
      padding: const EdgeInsets.only(top: 18, bottom: 8),
      child: Row(children: [
        Icon(icon, color: Theme.of(context).colorScheme.primary),
        const SizedBox(width: 10),
        Expanded(
            child: Text(label, style: Theme.of(context).textTheme.titleLarge))
      ]));
  /// `needs`: the permission behind the button. Without it, the button does not exist.
  Widget action(String text, IconData icon, VoidCallback run,
          {String? needs}) =>
      needs != null && workspace?.can(needs) == false
          ? const SizedBox.shrink()
          : FilledButton.tonalIcon(
          onPressed: busy ? null : run, icon: Icon(icon), label: Text(text));
  Widget card(String text) => Card(
      child: Padding(padding: const EdgeInsets.all(14), child: Text(text)));
  @override
  Widget build(BuildContext context) => Scaffold(
      appBar: AppBar(
          leading: backToWorkspace(context, institution),
          title: Text(title),
          actions: [
        IconButton(
            tooltip: 'Actualiser',
            onPressed: busy ? null : () => reload(),
            icon: const Icon(Icons.refresh))
      ]),
      body: SafeArea(
          child: loading
              ? const Center(child: CircularProgressIndicator())
              : !current || board == null
                  ? Center(
                      child: Padding(
                          padding: const EdgeInsets.all(24),
                          child:
                              Column(mainAxisSize: MainAxisSize.min, children: [
                            const Icon(Icons.cloud_off, size: 48),
                            Text(message ?? 'Accès à vérifier.'),
                            FilledButton(
                                onPressed: () => reload(),
                                child: const Text('Réessayer'))
                          ])))
                  : Center(
                      child: ConstrainedBox(
                          constraints: const BoxConstraints(maxWidth: 920),
                          child: ListView(
                              padding: const EdgeInsets.all(16),
                              children: [
                                Text(workspace!.institutionName,
                                    style: Theme.of(context)
                                        .textTheme
                                        .headlineSmall),
                                const SizedBox(height: 12),
                                if (busy) const LinearProgressIndicator(),
                                if (message != null) card(message!),
                                ...spaced(content(board as T, workspace!)),
                                const SizedBox(height: 24)
                              ])))));
}

class BoardFormDialog extends StatefulWidget {
  const BoardFormDialog(
      {super.key, required this.heading, required this.labels, this.initial});
  final String heading;
  final List<String> labels;
  final List<String>? initial;
  @override
  State<BoardFormDialog> createState() => _BoardFormDialogState();
}

class _BoardFormDialogState extends State<BoardFormDialog> {
  late final controllers = List.generate(widget.labels.length,
      (i) => TextEditingController(text: widget.initial?[i]));
  @override
  void dispose() {
    for (final c in controllers) {
      c.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
          title: Text(widget.heading),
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
                              border: const OutlineInputBorder())))
              ]))),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('Annuler')),
            FilledButton(
                onPressed: () => Navigator.pop(
                    context, controllers.map((c) => c.text.trim()).toList()),
                child: const Text('Valider'))
          ]);
}

String displayTime(BuildContext context, DateTime value) =>
    '${MaterialLocalizations.of(context).formatMediumDate(value.toLocal())} ${TimeOfDay.fromDateTime(value.toLocal()).format(context)}';
