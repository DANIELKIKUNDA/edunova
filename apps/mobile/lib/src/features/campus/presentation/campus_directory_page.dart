import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../application/load_campus_workspace.dart';
import '../domain/campus_directory.dart';
import 'campus_membership_actions.dart';
import 'campus_workspace_providers.dart';

/// Read-only institutional membership directory for the existing auditor
/// role. No editor, save/revoke/invite action or local storage dependency.
class CampusDirectoryPage extends ConsumerStatefulWidget {
  const CampusDirectoryPage({super.key, required this.institutionId});
  final String institutionId;

  @override
  ConsumerState<CampusDirectoryPage> createState() =>
      _CampusDirectoryPageState();
}

class _CampusDirectoryPageState extends ConsumerState<CampusDirectoryPage>
    with WidgetsBindingObserver {
  CampusDirectory? _directory;
  CampusWorkspaceFailure? _failure;
  final _search = TextEditingController();
  bool _loading = true;
  int _generation = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _reload();
  }

  @override
  void didUpdateWidget(covariant CampusDirectoryPage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.institutionId != oldWidget.institutionId) {
      _search.clear();
      _reload();
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _reload();
    } else {
      ++_generation;
      if (mounted) {
        _search.clear();
        setState(() {
          _directory = null;
          _failure = null;
          _loading = true;
        });
      }
    }
  }

  @override
  void dispose() {
    ++_generation;
    WidgetsBinding.instance.removeObserver(this);
    _search.dispose();
    super.dispose();
  }

  Future<void> _reload() async {
    final generation = ++_generation;
    setState(() {
      _directory = null;
      _failure = null;
      _loading = true;
    });
    try {
      final result =
          await ref.read(campusDirectoryQueryProvider)(widget.institutionId);
      if (!mounted || generation != _generation) return;
      setState(() {
        _directory = result;
        _loading = false;
      });
    } on CampusWorkspaceException catch (error) {
      if (!mounted || generation != _generation) return;
      _search.clear();
      setState(() {
        _failure = error.failure;
        _loading = false;
      });
    } catch (_) {
      if (!mounted || generation != _generation) return;
      _search.clear();
      setState(() {
        _failure = CampusWorkspaceFailure.unavailable;
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final data = _directory;
    final colors = Theme.of(context).colorScheme;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Membres et accès'),
        actions: [
          IconButton(
            tooltip: 'Actualiser l’annuaire',
            icon: const Icon(Icons.refresh_rounded),
            onPressed: _loading ? null : _reload,
          ),
        ],
      ),
      body: SafeArea(
        top: false,
        child: data == null
            ? Center(
                child: _loading
                    ? const CircularProgressIndicator()
                    : Padding(
                        padding: const EdgeInsets.all(24),
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(Icons.lock_outline,
                                size: 48, color: colors.primary),
                            const SizedBox(height: 16),
                            Text(
                              _failure == CampusWorkspaceFailure.unavailable
                                  ? 'Connexion nécessaire'
                                  : 'Accès institutionnel non autorisé',
                              style: Theme.of(context).textTheme.titleLarge,
                              textAlign: TextAlign.center,
                            ),
                            const SizedBox(height: 8),
                            const Text(
                              'L’annuaire n’est pas enregistré hors ligne. '
                              'Vos droits doivent être vérifiés par le serveur.',
                              textAlign: TextAlign.center,
                            ),
                            const SizedBox(height: 16),
                            FilledButton.icon(
                              onPressed: _reload,
                              icon: const Icon(Icons.refresh_rounded),
                              label: const Text('Réessayer'),
                            ),
                          ],
                        ),
                      ),
              )
            : _list(data),
      ),
    );
  }

  Widget _list(CampusDirectory data) {
    final query = _search.text.toLowerCase().trim();
    final filtered = data.members.where((member) {
      return query.isEmpty ||
          member.accountId.toLowerCase().contains(query) ||
          campusRoleLabel(member.role.wireValue)
              .toLowerCase()
              .contains(query) ||
          _label(member.state).toLowerCase().contains(query) ||
          (member.unitId ?? '').toLowerCase().contains(query);
    }).toList(growable: false);
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    return Align(
      alignment: Alignment.topCenter,
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 960),
        child: CustomScrollView(
          slivers: [
            SliverPadding(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
              sliver: SliverList.list(
                children: [
                  Card(
                    color: colors.primaryContainer,
                    elevation: 0,
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Icon(Icons.verified_user_outlined,
                              color: colors.onPrimaryContainer, size: 32),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  data.workspace.institutionName,
                                  style: theme.textTheme.titleLarge?.copyWith(
                                      color: colors.onPrimaryContainer),
                                ),
                                const SizedBox(height: 4),
                                Text(
                                  'Auditeur · Lecture seule',
                                  style: TextStyle(
                                      color: colors.onPrimaryContainer,
                                      fontWeight: FontWeight.w700),
                                ),
                                const SizedBox(height: 6),
                                Text(
                                  'Consultez l’état des accès institutionnels. '
                                  'Aucune modification depuis cet espace.',
                                  style: TextStyle(
                                      color: colors.onPrimaryContainer),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: _search,
                    onChanged: (_) => setState(() {}),
                    decoration: InputDecoration(
                      prefixIcon: const Icon(Icons.search_rounded),
                      labelText: 'Rechercher par identifiant, rôle ou état',
                      suffixIcon: query.isEmpty
                          ? null
                          : IconButton(
                              tooltip: 'Effacer la recherche',
                              onPressed: () => setState(_search.clear),
                              icon: const Icon(Icons.clear_rounded),
                            ),
                    ),
                  ),
                  const SizedBox(height: 12),
                  Text(
                    '${filtered.length} sur ${data.members.length} membres',
                    style: theme.textTheme.titleMedium
                        ?.copyWith(fontWeight: FontWeight.w700),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    'Le serveur fournit les identifiants de compte, les rôles et les états. '
                    'Les noms et coordonnées ne sont pas chargés.',
                    style: theme.textTheme.bodySmall
                        ?.copyWith(color: colors.onSurfaceVariant),
                  ),
                  if (filtered.isEmpty)
                    const Padding(
                      padding: EdgeInsets.symmetric(vertical: 24),
                      child: Text('Aucun membre correspondant.'),
                    ),
                ],
              ),
            ),
            SliverPadding(
              padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
              sliver: SliverList.builder(
                itemCount: filtered.length,
                itemBuilder: (context, index) {
                  final member = filtered[index];
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Card(
                      elevation: 0,
                      child: ListTile(
                        leading: Icon(
                          switch (member.state) {
                            CampusDirectoryMemberState.active =>
                              Icons.verified_user_outlined,
                            CampusDirectoryMemberState.invited =>
                              Icons.mark_email_unread_outlined,
                            CampusDirectoryMemberState.suspended =>
                              Icons.pause_circle_outline,
                            CampusDirectoryMemberState.revoked =>
                              Icons.person_off_outlined,
                          },
                        ),
                        title: Text(member.accountId),
                        subtitle: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                                '${campusRoleLabel(member.role.wireValue)} · ${_label(member.state)}'),
                            if (member.unitId != null)
                              Text('Périmètre : ${member.unitId}'),
                          ],
                        ),
                      ),
                    ),
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );
  }

  static String _label(CampusDirectoryMemberState state) =>
      campusStateLabel(state.name, 'active');
}
