import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/di/providers.dart';
import '../../../core/theme/tokens.dart';
import '../../campus/domain/campus_workspace.dart';
import '../../university_pedagogy/domain/teaching_models.dart';
import '../../university_pedagogy/presentation/secure_board.dart';
import '../application/access_ports.dart';
import '../domain/access_settings.dart';
import '../infrastructure/api_access.dart';

final _api = Provider<ApiAccess>((ref) => ApiAccess(
    ref.watch(apiClientProvider), ref.watch(identityRepositoryProvider)));
final accessReadProvider = Provider<AccessReadPort>((ref) => ref.watch(_api));
final studentHoldsReadProvider =
    Provider<StudentHoldsReadPort>((ref) => ref.watch(_api));
final studentHoldsCommandProvider =
    Provider<StudentHoldsCommandPort>((ref) => ref.watch(_api));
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
      access: workspace.may('settings.access_view')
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
              () => _edit(settings, null),
              needs: 'settings.access'),
          action('Reprendre les noms d’un modèle', Icons.badge_outlined,
              () => _model(settings),
              needs: 'settings.access'),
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
                  trailing: profile.fixed ||
                          workspace?.can('settings.access') != true
                      ? null
                      : IconButton(
                          tooltip: 'Dupliquer ${profile.title}',
                          onPressed:
                              busy ? null : () => _edit(settings, null, profile),
                          icon: const Icon(Icons.copy_outlined)),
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
                trailing: settings.functions.isEmpty ||
                        workspace?.can('settings.assign') != true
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
                  trailing: workspace?.can('settings.assign') != true ? null : IconButton(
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
            'Pour chaque situation, choisissez ce qu’elle bloque. Rien n’est bloqué tant que vous ne l’activez pas.'),
        for (final reason in rules.reasons) ...[
          section(reason.label, Icons.block_outlined),
          Card(
              child: Column(children: [
            for (final process in rules.processes)
              SwitchListTile(
                  title: Text(process.label),
                  value: reason.blocked.contains(process.code),
                  onChanged: busy
                      ? null
                      : (blocked) => perform(() => _commands.saveHoldRules(
                          institution,
                          rules,
                          rules.withProcess(reason, process.code, blocked)))),
          ])),
        ],
        const SizedBox(height: 12),
        card(
            'Un blocage pour une autre raison, ou une dérogation, se décide dans le dossier de l’étudiant.'),
      ];

  Future<void> _edit(AccessSettings settings, AccessProfile? profile,
      [AccessProfile? copyOf]) async {
    final result = await Navigator.of(context).push<_Edited>(MaterialPageRoute(
        builder: (_) =>
            AccessProfileEditor(
                settings: settings,
                profile: profile,
                copyOf: copyOf,
                readOnly: workspace?.can('settings.access') != true)));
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
  const AccessProfileEditor(
      {super.key,
      required this.settings,
      this.profile,
      this.copyOf,
      this.readOnly = false});
  final AccessSettings settings;
  final AccessProfile? profile, copyOf;
  final bool readOnly;
  @override
  State<AccessProfileEditor> createState() => _AccessProfileEditorState();
}

class _AccessProfileEditorState extends State<AccessProfileEditor> {
  AccessSettings get _settings => widget.settings;
  late final _title = TextEditingController(
      text: widget.copyOf == null
          ? widget.profile?.title
          : '${widget.copyOf!.title} (copie)');
  late Set<String> _chosen = {
    ...?(widget.copyOf ?? widget.profile)?.permissions
  };
  String _search = '';

  @override
  void dispose() {
    _title.dispose();
    super.dispose();
  }

  void _set(Iterable<String> codes, bool ticked) => setState(() => _chosen =
      ticked ? _settings.tick(_chosen, codes) : _settings.untick(_chosen, codes));

  void _save() {
    if (_title.text.trim().length < 2) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Donnez un nom à cette fonction.')));
      return;
    }
    Navigator.pop<_Edited>(
        context, (title: _title.text.trim(), permissions: _chosen));
  }

  Widget _box(AccessPermission permission) => CheckboxListTile(
      dense: true,
      controlAffinity: ListTileControlAffinity.leading,
      title: Text(permission.label),
      subtitle: permission.sensitive ? const Text('Droit sensible') : null,
      value: _chosen.contains(permission.code),
      onChanged: widget.readOnly
          ? null
          : (ticked) => _set([permission.code], ticked == true));

  /// One line ticks or unticks the whole group.
  Widget _group(String title, List<AccessPermission> boxes) {
    final count = boxes.where((p) => _chosen.contains(p.code)).length;
    return CheckboxListTile(
        controlAffinity: ListTileControlAffinity.leading,
        tristate: true,
        title: Text(title, style: Theme.of(context).textTheme.titleSmall),
        subtitle: const Text('Tout le groupe'),
        value: count == 0
            ? false
            : count == boxes.length
                ? true
                : null,
        onChanged: widget.readOnly
            ? null
            : (_) =>
                _set([for (final p in boxes) p.code], count < boxes.length));
  }

  Widget _module(String module) {
    final boxes = _settings.inModule(module);
    final groups = {for (final p in boxes) p.group};
    final count = boxes.where((p) => _chosen.contains(p.code)).length;
    return Card(
        child: ExpansionTile(
            key: PageStorageKey(module),
            title: Text(module),
            subtitle: Text('$count sur ${boxes.length}'),
            children: [
          for (final group in groups) ...[
            if (group.isNotEmpty)
              _group(group, boxes.where((p) => p.group == group).toList()),
            for (final permission in boxes.where((p) => p.group == group))
              Padding(
                  padding: const EdgeInsets.only(left: 16),
                  child: _box(permission)),
          ]
        ]));
  }

  @override
  Widget build(BuildContext context) {
    final asked = _search.trim().toLowerCase();
    final found = asked.length < 2
        ? null
        : _settings.permissions
            .where((p) =>
                '${p.module} ${p.group} ${p.label}'.toLowerCase().contains(asked))
            .toList();
    return Scaffold(
        appBar: AppBar(
            title: Text(widget.readOnly
                ? 'Permissions de la fonction'
                : widget.profile == null
                    ? 'Nouvelle fonction'
                    : 'Modifier la fonction')),
        bottomNavigationBar: widget.readOnly
            ? null
            : SafeArea(
                child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: FilledButton.icon(
                        onPressed: _save,
                        icon: const Icon(Icons.check_rounded),
                        label: const Text('Enregistrer')))),
        body: SafeArea(
            child: Center(
                child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 760),
                    child: ListView(
                        padding: const EdgeInsets.all(16),
                        children: [
                          TextField(
                              controller: _title,
                              readOnly: widget.readOnly,
                              maxLength: 80,
                              decoration: const InputDecoration(
                                  labelText:
                                      'Nom utilisé dans l’établissement')),
                          Text(
                              '${_chosen.length} permissions sur ${_settings.permissions.length}'),
                          for (final warning in _settings.warnings(_chosen))
                            Card(
                                child: ListTile(
                                    leading: const Icon(
                                        Icons.warning_amber_rounded,
                                        color: EduNovaColors.accent),
                                    title: Text(warning),
                                    subtitle: const Text(
                                        'Possible, mais à surveiller. Mieux vaut deux personnes.'))),
                          const SizedBox(height: 12),
                          TextField(
                              onChanged: (text) =>
                                  setState(() => _search = text),
                              decoration: const InputDecoration(
                                  prefixIcon: Icon(Icons.search),
                                  labelText: 'Chercher une permission')),
                          const SizedBox(height: 12),
                          if (found == null)
                            for (final module in _settings.modules)
                              _module(module)
                          else if (found.isEmpty)
                            const Text('Aucune permission trouvée.')
                          else
                            for (final permission in found) _box(permission),
                        ])))));
  }
}
