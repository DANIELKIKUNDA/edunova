import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/di/providers.dart';

/// Commercial status is display-only; every Campus service enforces its own RBAC.
/// A failed lookup never becomes an affirmative Campus entitlement.
class CampusLicenseStatus extends ConsumerWidget {
  const CampusLicenseStatus({super.key, required this.institutionId});
  final String institutionId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final access = ref.watch(campusCombinedAccessProvider(institutionId));
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
      child: access.when(
        skipLoadingOnRefresh: false,
        loading: () => const ListTile(
          dense: true,
          leading: Icon(Icons.hourglass_top_outlined),
          title: Text('Vérification de la licence Campus…'),
        ),
        error: (_, __) => ListTile(
          dense: true,
          leading: const Icon(Icons.wifi_off_outlined),
          title: const Text('Licence Campus non vérifiée'),
          subtitle: const Text(
            'Une connexion est nécessaire pour vérifier les droits institutionnels.',
          ),
          trailing: IconButton(
            tooltip: 'Réessayer la vérification',
            icon: const Icon(Icons.refresh_rounded),
            onPressed: () =>
                ref.invalidate(campusCombinedAccessProvider(institutionId)),
          ),
        ),
        data: (rights) => ListTile(
          dense: true,
          leading: Icon(
            rights.campusAccess ? Icons.verified_outlined : Icons.lock_outline,
          ),
          title: Text(
            rights.campusAccess
                ? 'Licence Campus active'
                : 'Licence Campus non active',
          ),
          subtitle: Text(
            rights.campusAccess
                ? (rights.campusAccessUntil == null
                      ? 'Accès institutionnel vérifié pour cette université.'
                      : 'Accès Campus valable jusqu’au ${rights.campusAccessUntil!.toLocal().day.toString().padLeft(2, '0')}/${rights.campusAccessUntil!.toLocal().month.toString().padLeft(2, '0')}/${rights.campusAccessUntil!.toLocal().year}.')
                : 'Votre accès personnel Gratuit ou Premium reste indépendant.',
          ),
        ),
      ),
    );
  }
}
