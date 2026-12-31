import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../commerce/presentation/campus_paid_checkout_dialog.dart';
import '../application/load_campus_workspace.dart';
import '../../daily_work/presentation/today_panel.dart';
import '../domain/campus_workspace.dart';
import 'campus_license_status.dart';
import 'campus_membership_actions.dart';
import 'campus_workspace_providers.dart';

/// Institution-specific, role-aware portal. The app's personal study workspace
/// is separate. Campus operations require a current server membership, never
/// an offline entitlement or a route parameter supplied by the browser.
class CampusWorkspacePage extends ConsumerStatefulWidget {
  const CampusWorkspacePage({super.key, required this.institutionId});
  final String institutionId;

  @override
  ConsumerState<CampusWorkspacePage> createState() =>
      _CampusWorkspacePageState();
}

class _CampusWorkspacePageState extends ConsumerState<CampusWorkspacePage>
    with WidgetsBindingObserver {
  CampusWorkspace? _workspace;
  CampusWorkspaceFailure? _failure;
  CampusWorkspaceGroup? _group;
  String? _notice;
  bool _loading = true;
  int _revision = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _reload();
  }

  @override
  void didUpdateWidget(covariant CampusWorkspacePage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.institutionId != widget.institutionId) {
      _group = null;
      _reload();
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _reload();
    } else {
      // Discard privileged navigation/tenant context in app switcher and
      // invalidate requests that might complete after a lifecycle change.
      ++_revision;
      if (mounted) {
        setState(() {
          _workspace = null;
          _failure = null;
          _notice = null;
          _loading = true;
        });
      }
    }
  }

  @override
  void dispose() {
    ++_revision;
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  Future<CampusWorkspace?> _reload() async {
    final revision = ++_revision;
    setState(() {
      _workspace = null;
      _failure = null;
      _notice = null;
      _loading = true;
    });
    try {
      final result = await ref.read(campusWorkspaceQueryProvider)(
        widget.institutionId,
      );
      if (!mounted || revision != _revision) return null;
      final groups = CampusWorkspacePolicy.actions(result)
          .map((action) => _entry(action).group)
          .toSet();
      setState(() {
        _workspace = result;
        if (!groups.contains(_group)) _group = null;
        _loading = false;
      });
      return result;
    } on CampusWorkspaceException catch (error) {
      if (!mounted || revision != _revision) return null;
      setState(() {
        _failure = error.failure;
        _loading = false;
      });
    } catch (_) {
      if (!mounted || revision != _revision) return null;
      setState(() {
        _failure = CampusWorkspaceFailure.unavailable;
        _loading = false;
      });
    }
    return null;
  }

  Future<void> _open(CampusWorkspaceAction action) async {
    final previous = _workspace;
    if (previous == null ||
        !CampusWorkspacePolicy.actions(previous).contains(action)) {
      return;
    }
    // A visible tile is not an authorization. Refresh before EVERY entry,
    // including modals, so loss of connection/revocation clears the dashboard.
    final current = await _reload();
    if (!mounted || current == null || !identical(_workspace, current)) return;
    if (!previous.sameAuthorization(current) ||
        !CampusWorkspacePolicy.actions(current).contains(action)) {
      setState(() {
        _notice = 'Vos droits ont changé. Vérifiez les nouveaux services.';
      });
      return;
    }
    final institutionId = current.institutionId;
    final path = Uri.encodeComponent(institutionId);
    switch (action) {
      case CampusWorkspaceAction.inviteMember:
        await showCampusInviteDialog(
          context,
          institutionId: institutionId,
          unitId: current.role == CampusWorkspaceRole.facultyAdmin
              ? current.unitId
              : null,
        );
      case CampusWorkspaceAction.admissionQueue:
        await context.push<void>('/campus/admissions/$path/queue');
      case CampusWorkspaceAction.renewLicense:
        await showDialog<void>(
          context: context,
          builder: (_) =>
              CampusPaidCheckoutDialog(institutionId: institutionId),
        );
      default:
        final route = _entry(action).route;
        if (route == null) return; // Exhaustive, no fabricated destination.
        await context.push<void>('/campus/$route/$path');
    }
    // The destination may have changed a role or accessed a different session.
    if (mounted && widget.institutionId == institutionId) await _reload();
  }

  Future<void> _openPersonalDownloads() async {
    final institutionId = widget.institutionId;
    // The returning route must not briefly expose an old role snapshot.
    ++_revision;
    setState(() {
      _workspace = null;
      _failure = null;
      _notice = null;
      _loading = true;
    });
    await context.push<void>('/offline-storage');
    if (mounted && widget.institutionId == institutionId) await _reload();
  }

  void _universities() {
    // A direct URL entry has no history. Return safely to the selector.
    if (context.canPop()) {
      context.pop();
    } else {
      context.go('/campus');
    }
  }

  @override
  Widget build(BuildContext context) {
    final current = _workspace;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Espace universitaire'),
        leading: IconButton(
          tooltip: 'Retour à mes universités',
          icon: const Icon(Icons.arrow_back_rounded),
          onPressed: _universities,
        ),
        actions: [
          IconButton(
            tooltip: 'Actualiser mes droits',
            onPressed: _loading ? null : _reload,
            icon: const Icon(Icons.refresh_rounded),
          ),
        ],
      ),
      body: SafeArea(
        top: false,
        child: current == null
            ? _loading
                ? const Center(
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        CircularProgressIndicator(),
                        SizedBox(height: 16),
                        Text('Vérification de votre accès…'),
                      ],
                    ),
                  )
                : _WorkspaceUnavailable(
                    failure: _failure ?? CampusWorkspaceFailure.unavailable,
                    onRetry: _reload,
                    onPersonal: _openPersonalDownloads,
                    onLogin: () => context.go('/login'),
                  )
            : _buildWorkspace(context, current),
      ),
    );
  }

  Widget _buildWorkspace(BuildContext context, CampusWorkspace current) {
    final actions = CampusWorkspacePolicy.actions(current);
    final groups = actions.map((entry) => _entry(entry).group).toSet();
    final visibleGroups = CampusWorkspaceGroup.values.where(groups.contains);
    final colors = Theme.of(context).colorScheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _InstitutionHeader(workspace: current),
        const Divider(height: 1),
        Expanded(
          child: LayoutBuilder(
            builder: (context, constraints) {
              // On narrow or large-text displays, don't squeeze the portal
              // between a large sidebar and a tiny content pane.
              final scale = MediaQuery.textScalerOf(context).scale(1);
              final desktop = constraints.maxWidth >= 1000 && scale <= 1.4;
              final content = _WorkspaceContent(
                actions: actions,
                group: _group,
                notice: _notice,
                onOpen: _open,
                onPersonal: _openPersonalDownloads,
                workspace: current,
                key: ValueKey(_group),
              );
              if (desktop) {
                return Row(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    SizedBox(
                      width: 248,
                      child: Material(
                        color: colors.surfaceContainerLow,
                        child: _WorkspaceNavigation(
                          groups: visibleGroups,
                          selected: _group,
                          onSelect: (value) => setState(() => _group = value),
                        ),
                      ),
                    ),
                    const VerticalDivider(width: 1),
                    Expanded(child: content),
                  ],
                );
              }
              return Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Material(
                    color: colors.surfaceContainerLow,
                    child: SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      padding: const EdgeInsets.symmetric(
                        horizontal: 16,
                        vertical: 8,
                      ),
                      child: Row(
                        children: [
                          _navChip(null),
                          for (final group in visibleGroups) ...[
                            const SizedBox(width: 8),
                            _navChip(group),
                          ],
                        ],
                      ),
                    ),
                  ),
                  Expanded(child: content),
                ],
              );
            },
          ),
        ),
      ],
    );
  }

  Widget _navChip(CampusWorkspaceGroup? group) => ChoiceChip(
        avatar: Icon(_groupIcon(group), size: 19),
        label: Text(_groupLabel(group)),
        selected: group == _group,
        visualDensity: VisualDensity.standard,
        materialTapTargetSize: MaterialTapTargetSize.padded,
        onSelected: (_) => setState(() => _group = group),
      );
}

class _InstitutionHeader extends StatelessWidget {
  const _InstitutionHeader({required this.workspace});
  final CampusWorkspace workspace;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final time = TimeOfDay.fromDateTime(workspace.verifiedAt).format(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
      child: Row(
        children: [
          _IconBadge(
            icon: Icons.account_balance_rounded,
            background: colors.primaryContainer,
            foreground: colors.onPrimaryContainer,
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  workspace.institutionName,
                  style: Theme.of(context).textTheme.titleLarge,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
                const SizedBox(height: 3),
                Text(workspace.titles.isEmpty
                    ? campusRoleLabel(workspace.role.wireValue)
                    : workspace.titles.join(' · ')),
                if (workspace.role == CampusWorkspaceRole.facultyAdmin)
                  const Text('Périmètre de votre faculté'),
                const SizedBox(height: 4),
                Text(
                  'Droits vérifiés à $time · Services en ligne',
                  style: Theme.of(context)
                      .textTheme
                      .bodySmall
                      ?.copyWith(color: colors.onSurfaceVariant),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

String _groupLabel(CampusWorkspaceGroup? group) => switch (group) {
      null => 'Vue d’ensemble',
      CampusWorkspaceGroup.organization => 'Organisation',
      CampusWorkspaceGroup.pedagogy => 'Pédagogie',
      CampusWorkspaceGroup.finance => 'Finances',
      CampusWorkspaceGroup.services => 'Services & vie universitaire',
      CampusWorkspaceGroup.license => 'Licence Campus',
    };
IconData _groupIcon(CampusWorkspaceGroup? group) => switch (group) {
      null => Icons.dashboard_outlined,
      CampusWorkspaceGroup.organization => Icons.account_tree_outlined,
      CampusWorkspaceGroup.pedagogy => Icons.school_outlined,
      CampusWorkspaceGroup.finance => Icons.account_balance_wallet_outlined,
      CampusWorkspaceGroup.services => Icons.apartment_outlined,
      CampusWorkspaceGroup.license => Icons.verified_outlined,
    };

class _WorkspaceNavigation extends StatelessWidget {
  const _WorkspaceNavigation({
    required this.groups,
    required this.selected,
    required this.onSelect,
  });
  final Iterable<CampusWorkspaceGroup> groups;
  final CampusWorkspaceGroup? selected;
  final ValueChanged<CampusWorkspaceGroup?> onSelect;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Padding(
          padding: const EdgeInsets.all(16),
          child: Text(
            'ESPACE CAMPUS',
            style: Theme.of(context).textTheme.labelLarge?.copyWith(
                  color: colors.onSurfaceVariant,
                  letterSpacing: 1.1,
                  fontWeight: FontWeight.w700,
                ),
          ),
        ),
        Expanded(
          child: ListView(
            padding: const EdgeInsets.symmetric(horizontal: 8),
            children: [
              for (final group in [null, ...groups])
                Padding(
                  padding: const EdgeInsets.only(bottom: 5),
                  child: ListTile(
                    key: ValueKey('nav-${group?.name ?? 'overview'}'),
                    selected: selected == group,
                    selectedTileColor: colors.secondaryContainer,
                    selectedColor: colors.onSecondaryContainer,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12),
                    ),
                    leading: Icon(_groupIcon(group)),
                    title: Text(_groupLabel(group)),
                    onTap: () => onSelect(group),
                  ),
                ),
            ],
          ),
        ),
        Padding(
          padding: const EdgeInsets.all(16),
          child: Text(
            'From Volcano Tech',
            style: Theme.of(context)
                .textTheme
                .labelMedium
                ?.copyWith(color: colors.onSurfaceVariant),
          ),
        ),
      ],
    );
  }
}

class _WorkspaceContent extends StatelessWidget {
  const _WorkspaceContent({
    super.key,
    required this.actions,
    required this.group,
    required this.notice,
    required this.onOpen,
    required this.onPersonal,
    required this.workspace,
  });
  final List<CampusWorkspaceAction> actions;
  final CampusWorkspaceGroup? group;
  final String? notice;
  final ValueChanged<CampusWorkspaceAction> onOpen;
  final VoidCallback onPersonal;
  final CampusWorkspace workspace;
  String get institutionId => workspace.institutionId;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final theme = Theme.of(context);
    return LayoutBuilder(
      builder: (context, constraints) {
        final wide = constraints.maxWidth >= 760;
        final padding = wide ? 28.0 : 16.0;
        return ListView(
          padding: EdgeInsets.all(padding),
          children: [
            if (notice != null)
              Card(
                color: colors.tertiaryContainer,
                child: ListTile(
                  leading: Icon(
                    Icons.info_outline,
                    color: colors.onTertiaryContainer,
                  ),
                  title: Text(
                    notice!,
                    style: TextStyle(color: colors.onTertiaryContainer),
                  ),
                ),
              ),
            if (group == null) ...[
              if (TodayPanel.concerns(workspace))
                TodayPanel(workspace: workspace)
              else
                Container(
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(20),
                  color: colors.primaryContainer,
                ),
                padding: EdgeInsets.all(wide ? 24 : 16),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (wide) ...[
                      Icon(
                        Icons.space_dashboard_rounded,
                        size: 44,
                        color: colors.onPrimaryContainer,
                      ),
                      const SizedBox(width: 18),
                    ],
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Votre espace de travail',
                            style: theme.textTheme.headlineSmall?.copyWith(
                              color: colors.onPrimaryContainer,
                              fontWeight: FontWeight.w800,
                            ),
                          ),
                          const SizedBox(height: 8),
                          Text(
                            'Retrouvez les services disponibles pour votre rôle. '
                            'Les droits sont revérifiés à chaque ouverture.',
                            style: TextStyle(color: colors.onPrimaryContainer),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 16),
              CampusLicenseStatus(
                key: ValueKey('workspace-license-$institutionId'),
                institutionId: institutionId,
              ),
            ],
            for (final section in CampusWorkspaceGroup.values)
              if ((group == null || group == section) &&
                  actions.any((a) => _entry(a).group == section)) ...[
                const SizedBox(height: 20),
                Text(
                  _sectionHeading(section),
                  style: theme.textTheme.titleLarge?.copyWith(
                    fontWeight: FontWeight.w800,
                  ),
                ),
                const SizedBox(height: 12),
                _ActionGrid(
                  actions:
                      actions.where((a) => _entry(a).group == section).toList(),
                  onOpen: onOpen,
                ),
              ],
            const SizedBox(height: 24),
            Card(
              color: colors.surfaceContainerLow,
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Icon(
                          Icons.cloud_off_outlined,
                          color: colors.onSurfaceVariant,
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Text(
                            'Hors connexion',
                            style: theme.textTheme.titleMedium?.copyWith(
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    const Text(
                      'Les services institutionnels nécessitent une connexion '
                      'et des droits actifs. Les documents personnels déjà '
                      'téléchargés restent accessibles dans votre espace personnel.',
                    ),
                    const SizedBox(height: 8),
                    OutlinedButton.icon(
                      onPressed: onPersonal,
                      icon: const Icon(Icons.download_outlined),
                      label: const Text('Mes téléchargements'),
                    ),
                  ],
                ),
              ),
            ),
          ],
        );
      },
    );
  }

  static String _sectionHeading(CampusWorkspaceGroup group) => switch (group) {
        CampusWorkspaceGroup.organization => 'Gestion de l’établissement',
        CampusWorkspaceGroup.pedagogy => 'Enseignement et apprentissage',
        CampusWorkspaceGroup.finance => 'Frais, caisse et recouvrement',
        CampusWorkspaceGroup.services => 'Vie et services du campus',
        CampusWorkspaceGroup.license => 'Abonnement institutionnel',
      };
}

class _ActionGrid extends StatelessWidget {
  const _ActionGrid({required this.actions, required this.onOpen});
  final List<CampusWorkspaceAction> actions;
  final ValueChanged<CampusWorkspaceAction> onOpen;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final scale = MediaQuery.textScalerOf(context).scale(1);
        final available = constraints.maxWidth;
        final columns = scale > 1.4
            ? 1
            : available >= 1140
                ? 3
                : available >= 600
                    ? 2
                    : 1;
        const gap = 12.0;
        final width = (available - gap * (columns - 1)) / columns;
        return Wrap(
          spacing: gap,
          runSpacing: gap,
          children: [
            for (final action in actions)
              SizedBox(
                width: width,
                child: _ActionCard(action: action, onTap: () => onOpen(action)),
              ),
          ],
        );
      },
    );
  }
}

class _IconBadge extends StatelessWidget {
  const _IconBadge({
    required this.icon,
    required this.background,
    required this.foreground,
  });
  final IconData icon;
  final Color background, foreground;

  @override
  Widget build(BuildContext context) => Container(
        width: 48,
        height: 48,
        decoration: BoxDecoration(
          color: background,
          borderRadius: BorderRadius.circular(13),
        ),
        alignment: Alignment.center,
        child: Icon(icon, color: foreground, size: 25),
      );
}

class _ActionCard extends StatelessWidget {
  const _ActionCard({required this.action, required this.onTap});
  final CampusWorkspaceAction action;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final entry = _entry(action);
    final colors = Theme.of(context).colorScheme;
    final isPedagogy = entry.group == CampusWorkspaceGroup.pedagogy;
    final isServices = entry.group == CampusWorkspaceGroup.services;
    final background = isPedagogy
        ? colors.secondaryContainer
        : isServices
            ? colors.tertiaryContainer
            : colors.primaryContainer;
    final foreground = isPedagogy
        ? colors.onSecondaryContainer
        : isServices
            ? colors.onTertiaryContainer
            : colors.onPrimaryContainer;
    return Semantics(
      key: ValueKey('campus-action-${action.name}'),
      button: true,
      enabled: true,
      label: entry.title,
      hint: entry.description,
      onTap: onTap,
      excludeSemantics: true,
      child: Card(
        margin: EdgeInsets.zero,
        elevation: 0,
        shape: RoundedRectangleBorder(
          side: BorderSide(color: colors.outlineVariant),
          borderRadius: BorderRadius.circular(16),
        ),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _IconBadge(
                  icon: entry.icon,
                  background: background,
                  foreground: foreground,
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        entry.title,
                        style: Theme.of(context)
                            .textTheme
                            .titleMedium
                            ?.copyWith(fontWeight: FontWeight.w700),
                      ),
                      const SizedBox(height: 5),
                      Text(
                        entry.description,
                        style: TextStyle(color: colors.onSurfaceVariant),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 8),
                Icon(
                  Icons.chevron_right_rounded,
                  color: colors.onSurfaceVariant,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _WorkspaceUnavailable extends StatelessWidget {
  const _WorkspaceUnavailable({
    required this.failure,
    required this.onRetry,
    required this.onPersonal,
    required this.onLogin,
  });
  final CampusWorkspaceFailure failure;
  final VoidCallback onRetry, onPersonal, onLogin;

  @override
  Widget build(BuildContext context) {
    final (icon, headline, description) = switch (failure) {
      CampusWorkspaceFailure.authentication => (
          Icons.lock_outline,
          'Session à vérifier',
          'Reconnectez-vous pour consulter cet espace universitaire.',
        ),
      CampusWorkspaceFailure.forbidden => (
          Icons.no_accounts_outlined,
          'Accès institutionnel non autorisé',
          'Ce compte ne possède pas de droits actifs sur cet établissement '
              'ou son périmètre a changé.',
        ),
      CampusWorkspaceFailure.unavailable => (
          Icons.wifi_off_outlined,
          'Connexion nécessaire',
          'Impossible de revérifier vos droits institutionnels. '
              'Aucune opération Campus n’est ouverte hors connexion.',
        ),
    };
    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(24),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 420),
          child: Column(
            children: [
              Icon(
                icon,
                size: 56,
                color: Theme.of(context).colorScheme.primary,
              ),
              const SizedBox(height: 16),
              Text(
                headline,
                style: Theme.of(context).textTheme.headlineSmall,
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 8),
              Text(description, textAlign: TextAlign.center),
              const SizedBox(height: 18),
              FilledButton.icon(
                icon: const Icon(Icons.refresh_rounded),
                label: const Text('Réessayer'),
                onPressed: onRetry,
              ),
              if (failure == CampusWorkspaceFailure.authentication) ...[
                const SizedBox(height: 8),
                OutlinedButton.icon(
                  onPressed: onLogin,
                  icon: const Icon(Icons.login_rounded),
                  label: const Text('Se reconnecter'),
                ),
              ],
              const SizedBox(height: 8),
              OutlinedButton.icon(
                icon: const Icon(Icons.download_outlined),
                label: const Text('Mes téléchargements'),
                onPressed: onPersonal,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Presentation-only metadata; each route below already exists in GoRouter.
/// No decorative non-functional action or future-lot placeholder appears.
class _Entry {
  const _Entry(
    this.group,
    this.icon,
    this.title,
    this.description, [
    this.route,
  ]);
  final CampusWorkspaceGroup group;
  final IconData icon;
  final String title, description;
  final String? route;
}

_Entry _entry(CampusWorkspaceAction action) => switch (action) {
      CampusWorkspaceAction.admissions => const _Entry(
          CampusWorkspaceGroup.organization,
          Icons.how_to_reg_outlined,
          'Admissions',
          'Campagnes, candidatures, pièces et décisions.',
          'admissions'),
      CampusWorkspaceAction.admissionCommittees => const _Entry(
          CampusWorkspaceGroup.pedagogy,
          Icons.groups_outlined,
          'Commissions d’admission',
          'Commission, voix et quorum.',
          'admission-committees'),
      CampusWorkspaceAction.admissionQueue => const _Entry(
          CampusWorkspaceGroup.organization,
          Icons.inbox_outlined,
          'Candidatures à traiter',
          'Vérifier les pièces et préparer les dossiers.'),
      CampusWorkspaceAction.studentSearch => const _Entry(
          CampusWorkspaceGroup.organization,
          Icons.person_search_outlined,
          'Trouver un étudiant',
          'Tout le dossier d’un étudiant sur un seul écran.',
          'student-search'),
      CampusWorkspaceAction.helpDesk => const _Entry(
          CampusWorkspaceGroup.organization,
          Icons.support_agent_outlined,
          'Guichet',
          'Traiter les demandes des étudiants jusqu’à la réponse ou au document.',
          'help-desk'),
      CampusWorkspaceAction.accessSettings => const _Entry(
          CampusWorkspaceGroup.organization,
          Icons.admin_panel_settings_outlined,
          'Rôles et règles',
          'Nommer les fonctions, cocher les permissions, régler les blocages.',
          'access-settings'),
      CampusWorkspaceAction.studentRecords => const _Entry(
          CampusWorkspaceGroup.organization,
          Icons.badge_outlined,
          'Scolarité',
          'Matricules, dossiers étudiants et inscriptions.',
          'student-records'),
      CampusWorkspaceAction.myStudentRecord => const _Entry(
          CampusWorkspaceGroup.pedagogy,
          Icons.folder_shared_outlined,
          'Mon dossier étudiant',
          'Mes cours, mes cotes, mes frais et mes demandes.',
          'my-student-overview'),
      CampusWorkspaceAction.organization => const _Entry(
          CampusWorkspaceGroup.organization,
          Icons.account_tree_outlined,
          'Organisation académique',
          'Structure, périodes, programmes, promotions et membres selon vos droits.',
          'setup',
        ),
      CampusWorkspaceAction.inviteMember => const _Entry(
          CampusWorkspaceGroup.organization,
          Icons.person_add_alt_1_outlined,
          'Inviter un membre',
          'Invitations aux enseignants et aux étudiants.',
        ),
      CampusWorkspaceAction.memberDirectory => const _Entry(
          CampusWorkspaceGroup.organization,
          Icons.badge_outlined,
          'Membres et accès',
          'Consulter l’annuaire institutionnel et les états des droits en lecture seule.',
          'members',
        ),
      CampusWorkspaceAction.academicRooms => const _Entry(
          CampusWorkspaceGroup.organization,
          Icons.meeting_room_outlined,
          'Salles académiques',
          'Affectation des salles aux séances et activités.',
          'academic-rooms',
        ),
      CampusWorkspaceAction.courses => const _Entry(
          CampusWorkspaceGroup.pedagogy,
          Icons.menu_book_outlined,
          'Cours et TP',
          'Cours de votre parcours, travaux pratiques et devoirs.',
          'courses',
        ),
      CampusWorkspaceAction.finance => const _Entry(CampusWorkspaceGroup.finance, Icons.account_balance_wallet_outlined, 'Finances universitaires', 'Frais, paiements, reçus et recouvrement selon votre rôle.', 'finance'),
      CampusWorkspaceAction.jury => const _Entry(CampusWorkspaceGroup.pedagogy, Icons.gavel_outlined, 'Jury et délibérations', 'Sessions, décisions officielles selon votre rôle.', 'jury'),
      CampusWorkspaceAction.teachingManagement => const _Entry(CampusWorkspaceGroup.pedagogy, Icons.school_outlined, 'Pédagogie universitaire', 'Cours, horaires et plans selon votre rôle.', 'pedagogy'),
      CampusWorkspaceAction.pedagogicalDashboard => const _Entry(
          CampusWorkspaceGroup.pedagogy,
          Icons.insights_outlined,
          'Suivi pédagogique',
          'Objectifs, progression et preuves des évaluations.',
          'intelligence',
        ),
      CampusWorkspaceAction.institutionalDashboard => const _Entry(
          CampusWorkspaceGroup.pedagogy,
          Icons.query_stats_rounded,
          'Tableau de bord académique',
          'Indicateurs et comparaisons autorisés pour votre périmètre.',
          'intelligence',
        ),
      CampusWorkspaceAction.campusServices => const _Entry(
          CampusWorkspaceGroup.services,
          Icons.apartment_outlined,
          'Services Campus',
          'Réservations de ressources et signalements.',
          'services',
        ),
      CampusWorkspaceAction.physicalLibrary => const _Entry(
          CampusWorkspaceGroup.services,
          Icons.local_library_outlined,
          'Bibliothèque physique',
          'Catalogue, exemplaires et prêts autorisés.',
          'physical-library',
        ),
      CampusWorkspaceAction.events => const _Entry(
          CampusWorkspaceGroup.services,
          Icons.event_available_outlined,
          'Événements',
          'Calendrier et inscriptions selon vos droits.',
          'events',
        ),
      CampusWorkspaceAction.alumni => const _Entry(
          CampusWorkspaceGroup.services,
          Icons.groups_outlined,
          'Réseau Alumni',
          'Réseau des anciens et opportunités vérifiées.',
          'alumni',
        ),
      CampusWorkspaceAction.renewLicense => const _Entry(
          CampusWorkspaceGroup.license,
          Icons.payments_outlined,
          'Renouveler Campus',
          'Consulter les offres et renouveler la licence.',
        ),
    };
