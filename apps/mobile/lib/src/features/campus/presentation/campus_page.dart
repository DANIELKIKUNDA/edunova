import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/di/providers.dart';
import 'campus_membership_actions.dart';
import 'campus_license_status.dart';
import '../domain/campus_workspace.dart';

/// Campus entry point. Institution IDs are obtained from the authenticated API,
/// never from a user-entered arbitrary tenant ID.
final campusMembershipsProvider = FutureProvider.autoDispose<List<Map<String, dynamic>>>((ref) =>
  ref.watch(campusIntelligenceGatewayProvider).institutions());

/// Private verified alumni discovery, including graduates without current enrollment.
final campusVerifiedAlumniProvider = FutureProvider.autoDispose<List<Map<String, dynamic>>>((ref) =>
  ref.watch(campusServicesGatewayProvider).alumniMyInstitutions());

class CampusPage extends ConsumerWidget {
  const CampusPage({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = Theme.of(context).colorScheme;
    final institutions = ref.watch(campusMembershipsProvider);
    final verifiedAlumni = ref.watch(campusVerifiedAlumniProvider);
    return Scaffold(appBar: AppBar(title: const Text('Mon université'), actions: [
      IconButton(
        tooltip: 'Mon compte',
        icon: const Icon(Icons.account_circle_outlined),
        onPressed: () => context.push('/profile'),
      ),
      IconButton(tooltip: 'Actualiser mes universités',
        onPressed: () => ref.invalidate(campusMembershipsProvider),
        icon: const Icon(Icons.refresh_rounded)),
    ]), body: ListView(padding: const EdgeInsets.all(18), children: [
      Container(padding: const EdgeInsets.all(22),
        decoration: BoxDecoration(gradient: LinearGradient(colors: [c.primaryContainer, c.secondaryContainer]),
          borderRadius: BorderRadius.circular(24)),
        child: const Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Icon(Icons.account_balance_rounded, size: 34), SizedBox(height: 14),
          Text('EduNova Campus', style: TextStyle(fontSize: 24, fontWeight: FontWeight.w900)),
          SizedBox(height: 6),
          Text('Votre espace académique institutionnel, connecté à votre université.'),
        ])),
      const SizedBox(height: 18),
      OutlinedButton.icon(
        icon: const Icon(Icons.add_business_outlined),
        label: const Text('Créer un établissement'),
        onPressed: () async {
          await context.push('/campus/setup');
          if (context.mounted) ref.invalidate(campusMembershipsProvider);
        },
      ),
      const SizedBox(height: 8),
      OutlinedButton.icon(onPressed:()=>context.push('/admissions'),icon:const Icon(Icons.school_outlined),label:const Text('Admissions et candidatures')),
      Text('Mes accès institutionnels', style: Theme.of(context).textTheme.titleLarge),
      const SizedBox(height: 10),
      institutions.when(
        skipLoadingOnRefresh: false,
        loading: () => const Padding(padding: EdgeInsets.all(20), child: Center(child: CircularProgressIndicator())),
        error: (e, _) => Card(child: Padding(padding: const EdgeInsets.all(16),
          child: Column(children: [
            Text(e is DioException && e.response?.statusCode == 401
                ? 'Connectez-vous pour consulter vos universités.'
                : 'Connexion nécessaire pour vérifier vos accès institutionnels.'),
            TextButton(onPressed: () => ref.invalidate(campusMembershipsProvider),
              child: const Text('Réessayer')),
          ]))),
        data: (rows) => rows.isEmpty
          ? const _CampusCard(icon: Icons.mark_email_unread_outlined,
              title: 'Aucune université associée',
              text: 'Une invitation institutionnelle est nécessaire pour accéder aux services Campus.')
          : Column(children: [
              for (final row in rows)
                Builder(builder: (context) {
                  final institution = row['institution'] is Map
                      ? Map<String, dynamic>.from(row['institution'] as Map) : <String, dynamic>{};
                  final membership = row['membership'] is Map
                      ? Map<String, dynamic>.from(row['membership'] as Map) : <String, dynamic>{};
                  final active = membership['state'] == 'active' && institution['state'] == 'active';
                  final role = (membership['role'] ?? '').toString();
                  final knownRole = CampusWorkspaceRole.fromWire(role);
                  final id = institution['id']?.toString() ?? '';
                  return Card(child: Column(children: [
                    ListTile(
                      leading: const Icon(Icons.domain_rounded),
                      title: Text((institution['name'] ?? 'Université').toString()),
                      subtitle: Text('${campusRoleLabel(role)} · ${campusStateLabel(membership['state'], institution['state'])}'),
                    ),
                    if (membership['state'] == 'invited' &&
                        institution['state'] == 'active' && id.isNotEmpty)
                      CampusInvitationAction(
                        key: ValueKey('invitation-$id'),
                        institutionId: id,
                        onAccepted: () => ref.invalidate(campusMembershipsProvider),
                      ),
                    if (active && id.isNotEmpty &&
                        knownRole != null &&
                        (role != 'faculty_admin' || (membership['unit_id'] is String && (membership['unit_id'] as String).isNotEmpty)))
                      Padding(
                        padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
                        child: SizedBox(width: double.infinity,
                          child: FilledButton.icon(
                            icon: const Icon(Icons.dashboard_outlined),
                            label: const Text('Ouvrir mon espace'),
                            onPressed: () async {
                              await context.push('/campus/workspace/${Uri.encodeComponent(id)}');
                              if (context.mounted) ref.invalidate(campusMembershipsProvider);
                            },
                          ),
                        ),
                      ),
                    if (active && id.isNotEmpty)
                      CampusLicenseStatus(institutionId: id),
                  ]));
                }),
            ]),
      ),
      const SizedBox(height: 12),
      TextButton.icon(
        icon: const Icon(Icons.school_outlined),
        label: const Text('Configurer mon parcours personnel'),
        onPressed: () => context.push('/onboarding'),
      ),
      const SizedBox(height: 8),
      const SizedBox(height: 18),
      Text('Mes universités Alumni vérifiées', style: Theme.of(context).textTheme.titleLarge),
      verifiedAlumni.when(
        loading: () => const LinearProgressIndicator(),
        error: (e, _) => TextButton(
          onPressed: () => ref.invalidate(campusVerifiedAlumniProvider),
          child: const Text('Actualiser mes accès Alumni')),
        data: (rows) => rows.isEmpty
          ? const ListTile(title: Text('Aucun réseau Alumni vérifié pour ce compte'),
              subtitle: Text('Un responsable universitaire doit d’abord valider votre profil.'))
          : Column(children: [for (final row in rows)
              if (row['institution_id'] is String && row['name'] is String)
                ListTile(leading: const Icon(Icons.school_outlined),
                  title: Text(row['name'] as String),
                  subtitle: const Text('Accès Alumni individuel vérifié'),
                  trailing: const Icon(Icons.chevron_right),
                  onTap: () => context.push(
                    '/campus/alumni/${Uri.encodeComponent(row['institution_id'] as String)}'))]),
      ),
      const SizedBox(height: 18),
      const _CampusCard(icon: Icons.verified_user_outlined,
        title: 'Accès selon votre rôle',
        text: 'Les tableaux enseignants et institutionnels ne sont accessibles qu’aux membres actifs autorisés. Le serveur vérifie aussi le périmètre de votre faculté.'),
      const _CampusCard(icon: Icons.cloud_off_outlined,
        title: 'Services universitaires en ligne',
        text: 'Les droits et données institutionnelles doivent être vérifiés par le serveur. Les téléchargements personnels restent indépendants.'),
      const SizedBox(height: 12),
      Center(child: Text('From Volcano Tech', style: TextStyle(color: c.onSurfaceVariant,
        fontSize: 12, fontWeight: FontWeight.w600))),
    ]));
  }
}

class _CampusCard extends StatelessWidget {
  const _CampusCard({required this.icon, required this.title, required this.text});
  final IconData icon;
  final String title, text;
  @override
  Widget build(BuildContext context) => Card(child: Padding(
    padding: const EdgeInsets.all(18),
    child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Icon(icon), const SizedBox(width: 14),
      Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(title, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16)),
        const SizedBox(height: 5), Text(text),
      ])),
    ]),
  ));
}
