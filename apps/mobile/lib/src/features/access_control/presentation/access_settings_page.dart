import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/di/providers.dart';
import '../../campus/domain/campus_workspace.dart';
import '../../university_pedagogy/domain/teaching_models.dart';
import '../../university_pedagogy/presentation/secure_board.dart';
import '../application/access_ports.dart';
import '../domain/access_settings.dart';
import '../infrastructure/api_access.dart';

final _api = Provider<ApiAccess>((ref) => ApiAccess(
    ref.watch(apiClientProvider), ref.watch(identityRepositoryProvider)));
final accessReadProvider = Provider<AccessReadPort>((ref) => ref.watch(_api));
final accessCommandProvider =
    Provider<AccessCommandPort>((ref) => ref.watch(_api));

typedef _Board = ({AccessSettings? access, HoldRules? holds});

/// The institution adapts EduNova to its own organisation, by ticking boxes.
class AccessSettingsPage extends ConsumerStatefulWidget {
  const AccessSettingsPage({super.key, required this.id});
  final String id;
  @override
  ConsumerState<AccessSettingsPage> createState() => _AccessSettingsState();
}

class _AccessSettingsState
    extends SecureBoardState<AccessSettingsPage, _Board> {
  int _tab = 0;
  @override
  String get institution => widget.id;
  @override
  String get title => 'Rôles et règles';
  AccessCommandPort get _commands => ref.read(accessCommandProvider);

  @override
  bool allowedIn(CampusWorkspace workspace) =>
      CampusWorkspacePolicy.actions(workspace)
          .contains(CampusWorkspaceAction.accessSettings);

  @override
  Future<_Board> readBoard(CampusWorkspace workspace) async {
    final reads = ref.read(accessReadProvider);
    return (
      access: workspace.may('settings.access')
          ? await reads.settings(institution)
          : null,
      holds: workspace.may('settings.holds')
          ? await reads.holdRules(institution)
          : null
    );
  }

  @override
  List<Widget> content(_Board board, CampusWorkspace workspace) {
    final access = board.access, holds = board.holds;
    final tabs = [
      if (access != null) ...[(0, 'Fonctions'), (1, 'Personnes')],
      if (holds != null) (2, 'Règles'),
    ];
    final tab = tabs.any((t) => t.$1 == _tab) ? _tab : tabs.first.$1;
    return [
      const SizedBox(height: 12),
      Wrap(spacing: 8, children: [
        for (final (index, label) in tabs)
          ChoiceChip(
              label: Text(label),
              selected: tab == index,
              onSelected: (_) => setState(() => _tab = index))
      ]),
      const SizedBox(height: 12),
      ...switch (tab) {
        0 => _functions(access!),
        1 => _people(access!),
        _ => _rules(holds!),
      }
    ];
  }

  List<Widget> _functions(AccessSettings settings) => [
        const Text(
            'Donnez à chaque fonction le nom utilisé chez vous, puis cochez ce qu’elle permet.'),
        const SizedBox(height: 12),
        Wrap(spacing: 8, runSpacing: 8, children: [
          action('Créer une fonction', Icons.add_rounded,
              () => _edit(settings, null)),
          action('Reprendre les noms d’un modèle', Icons.badge_outlined,
              () => _model(settings)),
        ]),
        const SizedBox(height: 12),
        for (final profile in settings.profiles)
          Card(
              child: ListTile(
                  leading: Icon(profile.fixed
                      ? Icons.lock_outline
                      : profile.custom
                          ? Icons.person_add_alt_outlined
                          : Icons.person_outline),
                  title: Text(profile.title),
                  subtitle: Text(profile.fixed
                      ? 'Droits fixes'
                      : '${profile.permissions.length} permissions sur ${settings.permissions.length}'),
                  trailing: profile.fixed
                      ? null
                      : const Icon(Icons.chevron_right),
                  onTap: profile.fixed || busy
                      ? null
                      : () => _edit(settings, profile))),
      ];

  List<Widget> _people(AccessSettings settings) => [
        const Text(
            'Ajoutez une fonction à une personne, pour tout l’établissement ou pour une seule section, faculté ou filière.'),
        const SizedBox(height: 12),
        if (settings.functions.isEmpty)
          card('Créez d’abord une fonction, par exemple « Chef de section soir ».'),
        for (final member in settings.members)
          Card(
              child: Column(children: [
            ListTile(
                title: Text(member.name),
                subtitle: Text(settings.titleOf(member.role)),
                trailing: settings.functions.isEmpty
                    ? null
                    : IconButton(
                        tooltip: 'Ajouter une fonction à ${member.name}',
                        onPressed: busy ? null : () => _assign(settings, member),
                        icon: const Icon(Icons.add_circle_outline))),
            for (final given in settings.assignments
                .where((a) => a.accountId == member.accountId))
              ListTile(
                  dense: true,
                  leading: const Icon(Icons.subdirectory_arrow_right),
                  title: Text(settings.titleOf(given.profileKey)),
                  subtitle: Text(given.unit ?? 'Tout l’établissement'),
                  trailing: IconButton(
                      tooltip:
                          'Retirer ${settings.titleOf(given.profileKey)}',
                      onPressed: busy
                          ? null
                          : () async {
                              if (await confirm(
                                  'Retirer cette fonction à ${member.name} ?')) {
                                await perform(() =>
                                    _commands.unassign(institution, given.id));
                              }
                            },
                      icon: const Icon(Icons.close_rounded))),
          ])),
      ];

  List<Widget> _rules(HoldRules rules) => [
        const Text(
            'Quand un étudiant a un paiement en retard, que faut-il bloquer ? Rien n’est bloqué tant que vous ne l’activez pas.'),
        const SizedBox(height: 12),
        for (final process in rules.processes)
          Card(
              child: SwitchListTile(
                  title: Text(process.label),
                  value: process.blocked,
                  onChanged: busy
                      ? null
                      : (blocked) => perform(() =>
                          _commands.saveHoldRules(institution, rules, {
                            for (final p in rules.processes)
                              if (p.code == process.code
                                  ? blocked
                                  : p.blocked)
                                p.code
                          })))),
      ];

  Future<void> _edit(AccessSettings settings, AccessProfile? profile) async {
    final result = await Navigator.of(context).push<_Edited>(MaterialPageRoute(
        builder: (_) =>
            AccessProfileEditor(settings: settings, profile: profile)));
    if (result != null) {
      await perform(() => _commands.saveProfile(
          institution, profile, result.title, result.permissions));
    }
  }

  Future<void> _model(AccessSettings settings) async {
    final code = await pick('Quel type d’établissement ?',
        [for (final m in settings.models) TeachingChoice(m.code, m.label)]);
    if (code != null &&
        await confirm(
            'Les noms des fonctions vont changer. Les permissions cochées restent les mêmes.')) {
      await perform(() => _commands.applyModel(institution, code));
    }
  }

  Future<void> _assign(AccessSettings settings, AccessMember member) async {
    final profile = await pick('Quelle fonction ?', [
      for (final p in settings.functions) TeachingChoice(p.key, p.title)
    ]);
    if (profile == null || !mounted) return;
    final unit = await pick('Pour quelle partie ?', [
      const TeachingChoice('', 'Tout l’établissement'),
      for (final u in settings.units) TeachingChoice(u.code, u.label)
    ]);
    if (unit == null) return;
    await perform(() => _commands.assign(institution, member.accountId, profile,
        unit.isEmpty ? null : unit));
  }
}

typedef _Edited = ({String title, Set<String> permissions});

class AccessProfileEditor extends StatefulWidget {
  const AccessProfileEditor({super.key, required this.settings, this.profile});
  final AccessSettings settings;
  final AccessProfile? profile;
  @override
  State<AccessProfileEditor> createState() => _AccessProfileEditorState();
}

class _AccessProfileEditorState extends State<AccessProfileEditor> {
  late final _title = TextEditingController(text: widget.profile?.title);
  late final _chosen = {...?widget.profile?.permissions};

  @override
  void dispose() {
    _title.dispose();
    super.dispose();
  }

  void _save() {
    if (_title.text.trim().length < 2) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Donnez un nom à cette fonction.')));
      return;
    }
    Navigator.pop<_Edited>(
        context, (title: _title.text.trim(), permissions: _chosen));
  }

  @override
  Widget build(BuildContext context) => Scaffold(
      appBar: AppBar(
          title: Text(widget.profile == null
              ? 'Nouvelle fonction'
              : 'Modifier la fonction')),
      body: SafeArea(
          child: Center(
              child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 760),
                  child: ListView(padding: const EdgeInsets.all(16), children: [
                    TextField(
                        controller: _title,
                        maxLength: 80,
                        decoration: const InputDecoration(
                            labelText: 'Nom utilisé dans l’établissement')),
                    for (final module in widget.settings.modules)
                      Card(
                          child: Column(children: [
                        ListTile(
                            title: Text(module,
                                style:
                                    Theme.of(context).textTheme.titleMedium)),
                        for (final permission in widget.settings.permissions
                            .where((p) => p.module == module))
                          CheckboxListTile(
                              title: Text(permission.label),
                              subtitle: permission.sensitive
                                  ? const Text('Droit sensible')
                                  : null,
                              value: _chosen.contains(permission.code),
                              onChanged: (ticked) => setState(() =>
                                  ticked == true
                                      ? _chosen.add(permission.code)
                                      : _chosen.remove(permission.code)))
                      ])),
                    const SizedBox(height: 12),
                    FilledButton.icon(
                        onPressed: _save,
                        icon: const Icon(Icons.check_rounded),
                        label: const Text('Enregistrer')),
                    const SizedBox(height: 24),
                  ])))));
}
