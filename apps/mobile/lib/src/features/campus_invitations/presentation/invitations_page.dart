import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../shared/format/readable_date.dart';
import '../../campus/application/campus_setup_projection.dart';
import '../../campus/domain/campus_workspace.dart';
import '../../campus/presentation/campus_membership_actions.dart';
import '../../university_pedagogy/presentation/secure_board.dart';
import '../domain/invitation.dart';
import 'invitation_providers.dart';

/// Invite people by e-mail or phone, share their code, follow who has not answered.
class InvitationsPage extends ConsumerStatefulWidget {
  const InvitationsPage({super.key, required this.id});
  final String id;
  @override
  ConsumerState<InvitationsPage> createState() => _InvitationsState();
}

class _InvitationsState
    extends SecureBoardState<InvitationsPage, InvitationBoard> {
  final _contacts = TextEditingController();
  String? _role, _unit;

  /// Codes are shown once: the server only keeps their fingerprint.
  List<SentInvitation> _sent = const [];

  @override
  String get institution => widget.id;
  @override
  String get title => 'Inviter des personnes';
  @override
  bool allowedIn(CampusWorkspace workspace) => workspace.may('members.invite');
  @override
  Future<InvitationBoard> readBoard(CampusWorkspace workspace) =>
      ref.read(invitationReadProvider).board(institution);

  @override
  void dispose() {
    _contacts.dispose();
    super.dispose();
  }

  List<String> _roles(CampusWorkspace w) => campusOfferedRoles({
        'role': w.role.wireValue,
        'state': 'active',
        'permissions': [...?w.permissions],
      });

  bool _needsUnit(CampusWorkspace w) =>
      _role == 'faculty_admin' || w.role == CampusWorkspaceRole.facultyAdmin;

  Future<void> _invite(CampusWorkspace workspace) async {
    final typed = TypedContacts.read(_contacts.text);
    if (typed.wrong.isNotEmpty) {
      return invalid('À corriger : ${typed.wrong.take(3).join(', ')}');
    }
    if (typed.valid.isEmpty) return invalid('Écrivez au moins une adresse.');
    if (_role == null) return invalid('Choisissez une fonction.');
    if (_needsUnit(workspace) && _unit == null) {
      return invalid('Choisissez la faculté ou le programme.');
    }
    await _send(typed.valid, _role!, _unit);
  }

  Future<void> _send(List<String> contacts, String role, String? unit) async {
    if (busy || !current) return;
    setState(() => busy = true);
    String? notice;
    try {
      await checkAuthorization();
      final sent = await ref
          .read(invitationCommandProvider)
          .invite(institution, contacts, role, unit);
      _sent = sent;
      _contacts.clear();
    } catch (error) {
      notice = invitationError(error);
    }
    if (!mounted) return;
    setState(() => busy = false);
    await reload(notice: notice);
  }

  Future<void> _cancel(PendingInvitation invitation) async {
    if (!await confirm('Annuler l’invitation de ${invitation.contact} ?')) {
      return;
    }
    await perform(() =>
        ref.read(invitationCommandProvider).cancel(institution, invitation));
    _sent = [
      for (final s in _sent)
        if (s.invitation.id != invitation.id) s
    ];
    if (mounted) setState(() {});
  }

  @override
  List<Widget> content(InvitationBoard board, CampusWorkspace workspace) {
    final waiting = board.pending
        .where((p) => !_sent.any((s) => s.invitation.id == p.id))
        .toList();
    return [
      if (_sent.isNotEmpty) ...[
        _heading('À envoyer maintenant'),
        const Text(
            'Partagez chaque message avec la personne. Le code ne sera plus affiché ensuite, mais vous pourrez en créer un nouveau.'),
        for (final sent in _sent) _share(sent, workspace),
      ],
      _form(board, workspace),
      _heading('En attente (${waiting.length})'),
      if (waiting.isEmpty)
        card('Personne d’autre n’a encore une réponse à donner.'),
      for (final invitation in waiting) _pending(invitation, board),
    ];
  }

  Widget _heading(String text) => Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Text(text,
          style: Theme.of(context)
              .textTheme
              .titleLarge
              ?.copyWith(fontWeight: FontWeight.w800)));

  Widget _form(InvitationBoard board, CampusWorkspace workspace) => Card(
      child: Padding(
          padding: const EdgeInsets.all(16),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            TextField(
                controller: _contacts,
                minLines: 3,
                maxLines: 8,
                keyboardType: TextInputType.multiline,
                decoration: const InputDecoration(
                    labelText: 'E-mails ou téléphones',
                    helperText:
                        'Un par ligne. Vous pouvez coller une liste entière.',
                    alignLabelWithHint: true)),
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
                initialValue: _role,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Fonction'),
                items: [
                  for (final role in _roles(workspace))
                    DropdownMenuItem(
                        value: role, child: Text(campusRoleLabel(role)))
                ],
                onChanged: (value) => setState(() => _role = value)),
            const SizedBox(height: 12),
            DropdownButtonFormField<String?>(
                initialValue: _unit,
                isExpanded: true,
                decoration:
                    const InputDecoration(labelText: 'Faculté ou programme'),
                items: [
                  if (!_needsUnit(workspace))
                    const DropdownMenuItem(
                        value: null, child: Text('Tout l’établissement')),
                  for (final unit in board.units)
                    DropdownMenuItem(value: unit.id, child: Text(unit.name))
                ],
                onChanged: (value) => setState(() => _unit = value)),
            const SizedBox(height: 16),
            FilledButton.icon(
                onPressed: busy ? null : () => _invite(workspace),
                icon: const Icon(Icons.person_add_alt_1_outlined),
                label: const Text('Créer les invitations')),
          ])));

  Widget _share(SentInvitation sent, CampusWorkspace workspace) {
    final text = invitationMessage(
        sent,
        workspace.institutionName,
        campusRoleLabel(sent.invitation.role),
        joinLink(sent.code));
    return Card(
        child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(sent.invitation.contact,
                      style: Theme.of(context).textTheme.titleMedium),
                  SelectableText(sent.readableCode,
                      style: const TextStyle(
                          fontWeight: FontWeight.w800, letterSpacing: 1.2)),
                  const SizedBox(height: 10),
                  Wrap(spacing: 8, runSpacing: 8, children: [
                    for (final channel
                        in invitationChannels(sent.invitation.contact, text))
                      FilledButton.tonal(
                          onPressed: () => _openChannel(channel.uri),
                          child: Text(channel.label)),
                    OutlinedButton.icon(
                        onPressed: () async {
                          await Clipboard.setData(ClipboardData(text: text));
                          invalid('Message copié.');
                        },
                        icon: const Icon(Icons.copy_rounded, size: 18),
                        label: const Text('Copier')),
                  ]),
                ])));
  }

  Future<void> _openChannel(Uri uri) async {
    var opened = false;
    try {
      opened = await launchUrl(uri, mode: LaunchMode.externalApplication);
    } catch (_) {
      // No application for this on the device.
    }
    if (!opened) invalid('Impossible d’ouvrir. Copiez le message.');
  }

  Widget _pending(PendingInvitation invitation, InvitationBoard board) => Card(
      child: ListTile(
          leading: Icon(invitation.expired
              ? Icons.timer_off_outlined
              : Icons.hourglass_top_rounded),
          title: Text(invitation.contact),
          subtitle: Text([
            campusRoleLabel(invitation.role),
            if (board.unitName(invitation.unitId) case final String unit) unit,
            invitation.expired
                ? 'plus valable'
                : 'valable jusqu’au ${readableDay(invitation.expiresAt.toLocal())}',
          ].join(' · ')),
          trailing: PopupMenuButton<bool>(
              tooltip: 'Gérer l’invitation de ${invitation.contact}',
              enabled: !busy,
              onSelected: (again) => again
                  ? _send([invitation.contact], invitation.role,
                      invitation.unitId)
                  : _cancel(invitation),
              itemBuilder: (_) => const [
                    PopupMenuItem(
                        value: true, child: Text('Créer un nouveau code')),
                    PopupMenuItem(value: false, child: Text('Annuler')),
                  ])));
}

/// On the web, the address people already use. A phone does not know it: the code is enough.
String joinLink(String code) {
  final base = Uri.base;
  return base.scheme.startsWith('http')
      ? '${base.origin}${base.path}#/join?code=$code'
      : '';
}
