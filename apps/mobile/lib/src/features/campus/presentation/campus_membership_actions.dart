import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/di/providers.dart';

String campusRoleLabel(String role) => const {
  'owner': 'Responsable de l’établissement',
  'rector': 'Recteur',
  'admin': 'Administrateur',
  'academic_admin': 'Secrétaire académique',
  'faculty_admin': 'Doyen de faculté',
  'teacher': 'Enseignant',
  'student': 'Étudiant',
  'auditor': 'Auditeur',
  'cashier': 'Caissier',
  'finance_officer': 'Responsable financier',
  'registrar': 'Apparitorat',
}[role] ?? 'Rôle non reconnu';

String campusStateLabel(Object? membership, Object? institution) {
  if (institution != 'active') return 'Établissement indisponible';
  return const {
    'active': 'Accès actif',
    'invited': 'Invitation en attente',
    'suspended': 'Accès suspendu',
    'revoked': 'Accès révoqué',
  }[membership] ?? 'Accès non vérifié';
}

String _membershipError(Object error) {
  if (error is DioException) {
    switch (error.response?.statusCode) {
      case 401: return 'Reconnectez-vous avant de continuer.';
      case 403: return 'Cette action n’est plus autorisée.';
      case 409: return 'La situation a changé. Actualisez vos accès.';
      case 422: return 'Invitation ou compte non valide. Vérifiez les informations.';
    }
  }
  return 'Opération non confirmée. Vérifiez votre connexion et réessayez.';
}

class CampusInvitationAction extends ConsumerStatefulWidget {
  const CampusInvitationAction({super.key, required this.institutionId, required this.onAccepted});
  final String institutionId;
  final VoidCallback onAccepted;
  @override
  ConsumerState<CampusInvitationAction> createState() => _CampusInvitationActionState();
}

class _CampusInvitationActionState extends ConsumerState<CampusInvitationAction> {
  bool _busy = false;
  String? _error;

  Future<void> _accept() async {
    if (_busy) return;
    setState(() { _busy = true; _error = null; });
    try {
      await ref.read(campusIntelligenceGatewayProvider).acceptInvitation(widget.institutionId);
      if (!mounted) return;
      // Only refreshed server membership, never the local response, opens access.
      widget.onAccepted();
    } catch (error) {
      if (mounted) setState(() { _error = _membershipError(error); _busy = false; });
    }
  }

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      const Text('Acceptez cette invitation pour rejoindre votre établissement.'),
      if (_error != null) Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
      FilledButton(
        onPressed: _busy ? null : _accept,
        child: Text(_busy ? 'Acceptation…' : 'Accepter l’invitation'),
      ),
    ]),
  );
}
