import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/di/providers.dart';

String campusRoleLabel(String role) => const {
  'owner': 'Responsable de l’établissement',
  'rector': 'Recteur',
  'admin': 'Administrateur',
  'academic_admin': 'Administrateur académique',
  'faculty_admin': 'Administrateur de faculté',
  'teacher': 'Enseignant',
  'student': 'Étudiant',
  'auditor': 'Auditeur',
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

class CampusInviteMemberAction extends ConsumerWidget {
  const CampusInviteMemberAction({super.key, required this.institutionId, this.unitId});
  final String institutionId;
  final String? unitId;
  @override
  Widget build(BuildContext context, WidgetRef ref) => OutlinedButton.icon(
    icon: const Icon(Icons.person_add_alt_1_outlined),
    label: const Text('Inviter un membre'),
    onPressed: () => showDialog<void>(
      context: context,
      builder: (_) => _InviteDialog(institutionId: institutionId, unitId: unitId),
    ),
  );
}

class _InviteDialog extends ConsumerStatefulWidget {
  const _InviteDialog({required this.institutionId, this.unitId});
  final String institutionId;
  final String? unitId;
  @override
  ConsumerState<_InviteDialog> createState() => _InviteDialogState();
}

class _InviteDialogState extends ConsumerState<_InviteDialog> {
  final _account = TextEditingController();
  final _form = GlobalKey<FormState>();
  String _role = 'student';
  String? _error;
  bool _busy = false;
  @override
  void dispose() { _account.dispose(); super.dispose(); }

  Future<void> _send() async {
    if (_busy || !_form.currentState!.validate()) return;
    setState(() { _busy = true; _error = null; });
    try {
      await ref.read(campusIntelligenceGatewayProvider).inviteMember(
        widget.institutionId, accountId: _account.text.trim(),
        role: _role, unitId: widget.unitId,
      );
      if (!mounted) return;
      final messenger = ScaffoldMessenger.of(context);
      Navigator.pop(context);
      messenger.showSnackBar(const SnackBar(content: Text('Invitation enregistrée. Le membre doit l’accepter dans Mon université.')));
    } catch (error) {
      if (mounted) setState(() { _error = _membershipError(error); _busy = false; });
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Inviter un membre'),
    content: SingleChildScrollView(child: Form(key: _form, child: Column(
      mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const Text('Demandez au membre son identifiant EduNova, visible dans Moi.'),
        TextFormField(controller: _account, enabled: !_busy,
          decoration: const InputDecoration(labelText: 'Identifiant du compte'),
          validator: (value) => RegExp(r'^[a-zA-Z0-9_-]{1,64}$').hasMatch(value?.trim() ?? '')
              ? null : 'Identifiant de compte requis'),
        const SizedBox(height: 12),
        DropdownButtonFormField<String>(
          initialValue: _role, decoration: const InputDecoration(labelText: 'Rôle'),
          items: const [
            DropdownMenuItem(value: 'student', child: Text('Étudiant')),
            DropdownMenuItem(value: 'teacher', child: Text('Enseignant')),
          ],
          onChanged: _busy ? null : (value) {
            if (value != null) setState(() => _role = value);
          },
        ),
        if (widget.unitId != null)
          const Text('Invitation limitée au périmètre de votre faculté.'),
        if (_error != null) Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
      ],
    ))),
    actions: [
      TextButton(onPressed: _busy ? null : () => Navigator.pop(context), child: const Text('Annuler')),
      FilledButton(onPressed: _busy ? null : _send, child: Text(_busy ? 'Envoi…' : 'Inviter')),
    ],
  );
}
