import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../campus/domain/campus_workspace.dart';
import '../../campus/presentation/campus_workspace_providers.dart';
import '../../identity/infrastructure/secure_session_store.dart';
import '../application/admission_ports.dart';
import '../application/staff_admission_ports.dart';
import 'admission_providers.dart';
import 'candidate_admissions_page.dart';

/// Screen-local projections only. Every operation verifies the live membership
/// again; a command failure or lifecycle suspension clears confidential views.
abstract class StaffRemoteState<W extends ConsumerStatefulWidget, T>
    extends ConsumerState<W> with WidgetsBindingObserver {
  String get institution;
  CampusWorkspaceAction get capability;
  Future<T> fetch(StaffAdmissionQueries queries);
  T? data;
  CampusWorkspace? workspace;
  String? error;
  bool busy = true;
  int _generation = 0;
  /// Is the button's permission held? With an older server the page's rule stands.
  bool can(String permission) => workspace?.can(permission) ?? true;
  StaffAdmissionQueries get queries => ref.read(staffAdmissionQueriesProvider);
  StaffAdmissionCommands get commands =>
      ref.read(staffAdmissionCommandsProvider);
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    reload();
  }

  @override
  void dispose() {
    ++_generation;
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      reload();
    } else if (state == AppLifecycleState.paused ||
        state == AppLifecycleState.hidden) {
      ++_generation;
      if (mounted) {
        setState(() {
          data = null;
          workspace = null;
          busy = true;
          error = null;
        });
      }
    }
  }

  Future<CampusWorkspace> _authorize() async {
    final current = await ref.read(campusWorkspaceQueryProvider)(institution);
    if (!CampusWorkspacePolicy.actions(current).contains(capability)) {
      throw const AdmissionFailure('forbidden');
    }
    return current;
  }

  Future<void> reload() async {
    final generation = ++_generation,
        session = SecureSessionStore.sessionRevision;
    setState(() {
      data = null;
      workspace = null;
      error = null;
      busy = true;
    });
    try {
      final current = await _authorize();
      final value = await fetch(queries);
      if (!mounted ||
          generation != _generation ||
          session != SecureSessionStore.sessionRevision) {
        return;
      }
      setState(() {
        data = value;
        workspace = current;
        busy = false;
      });
    } catch (e) {
      if (mounted && generation == _generation) {
        setState(() {
          error = admissionError(e);
          busy = false;
        });
      }
    }
  }

  Future<R?> perform<R>(Future<R> Function(StaffAdmissionCommands) run) async {
    if (busy || workspace == null) return null;
    final prior = workspace!, generation = ++_generation;
    setState(() => busy = true);
    try {
      final current = await _authorize();
      if (!prior.sameAuthorization(current) ||
          !mounted ||
          generation != _generation) {
        throw const AdmissionFailure('forbidden');
      }
      final result = await run(commands);
      if (!mounted || generation != _generation) return null;
      await reload();
      return workspace == null ? null : result;
    } catch (e) {
      if (mounted && generation == _generation) {
        setState(() {
          data = null;
          workspace = null;
          error = admissionError(e);
          busy = false;
        });
      }
      return null;
    }
  }

  Widget screen(
          String title, IconData icon, String subtitle, List<Widget> content) =>
      AdmissionScaffold(title: title, actions: [
        IconButton(
            tooltip: 'Actualiser',
            onPressed: busy ? null : reload,
            icon: const Icon(Icons.refresh))
      ], children: [
        AdmissionHeader(icon: icon, title: title, subtitle: subtitle),
        if (busy) const LinearProgressIndicator(),
        if (error != null)
          OnlineNotice(message: error!, onRetry: busy ? null : reload),
        if (data != null && !busy) ...content,
      ]);
}

Future<bool> confirmAdmission(
        BuildContext context, String title, String message) async =>
    await showDialog<bool>(
        context: context,
        builder: (c) =>
            AlertDialog(title: Text(title), content: Text(message), actions: [
              TextButton(
                  onPressed: () => Navigator.pop(c, false),
                  child: const Text('Annuler')),
              FilledButton(
                  onPressed: () => Navigator.pop(c, true),
                  child: const Text('Confirmer')),
            ])) ==
    true;
Future<String?> askAdmissionReason(BuildContext context, String title,
    {String label = 'Motif obligatoire', bool optional = false}) async {
  final controller = TextEditingController();
  final form = GlobalKey<FormState>();
  try {
    return await showDialog<String>(
        context: context,
        builder: (c) => AlertDialog(
                title: Text(title),
                content: Form(
                    key: form,
                    child: TextFormField(
                        controller: controller,
                        decoration: InputDecoration(labelText: label),
                        maxLines: 3,
                        validator: (v) =>
                            !optional && (v?.trim().isEmpty ?? true)
                                ? 'Motif obligatoire'
                                : null)),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(c),
                      child: const Text('Annuler')),
                  FilledButton(
                      onPressed: () {
                        if (form.currentState?.validate() == true) {
                          Navigator.pop(c, controller.text.trim());
                        }
                      },
                      child: const Text('Confirmer'))
                ]));
  } finally {
    controller.dispose();
  }
}

Future<T?> chooseAdmission<T>(BuildContext context, String title,
    List<T> choices, String Function(T) label) async {
  return showDialog<T>(
      context: context,
      builder: (c) => AlertDialog(
              title: Text(title),
              content: SizedBox(
                  width: 460,
                  child: choices.isEmpty
                      ? const Text(
                          'Aucun choix disponible. Vérifiez la structure académique et les droits.')
                      : ListView(shrinkWrap: true, children: [
                          for (final choice in choices)
                            ListTile(
                                title: Text(label(choice)),
                                onTap: () => Navigator.pop(c, choice),
                                trailing: const Icon(Icons.chevron_right))
                        ])),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(c),
                    child: const Text('Annuler'))
              ]));
}

Widget admissionSection(BuildContext context, String title) => Padding(
    padding: const EdgeInsets.only(top: 20, bottom: 8),
    child: Text(title, style: Theme.of(context).textTheme.titleLarge));
Widget admissionEmpty(String title, String subtitle, IconData icon) => Card(
    child: ListTile(
        leading: Icon(icon), title: Text(title), subtitle: Text(subtitle)));
