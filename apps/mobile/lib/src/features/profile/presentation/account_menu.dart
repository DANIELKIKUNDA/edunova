import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/di/providers.dart';
import '../../../core/theme/tokens.dart';

/// Signs this device out and returns to the sign-in page.
Future<void> signOut(BuildContext context, WidgetRef ref) async {
  final sure = await showDialog<bool>(
    context: context,
    builder: (dialog) => AlertDialog(
      title: const Text('Se déconnecter ?'),
      content: const Text('Vous pourrez vous reconnecter à tout moment.'),
      actions: [
        TextButton(
            onPressed: () => Navigator.pop(dialog, false),
            child: const Text('Rester')),
        FilledButton(
            onPressed: () => Navigator.pop(dialog, true),
            child: const Text('Se déconnecter')),
      ],
    ),
  );
  if (sure != true) return;
  await ref.read(identityRepositoryProvider).logout();
  if (!context.mounted) return;
  ref.invalidate(authSessionProvider);
  context.go('/login');
}

enum _AccountChoice { profile, preferences, security, spaces, signOut, signIn }

/// The user's account, at the foot of the sidebar on a computer.
class AccountMenuButton extends ConsumerWidget {
  const AccountMenuButton(
      {super.key,
      required this.extended,
      required this.selected,
      required this.onProfile});
  final bool extended, selected;
  final VoidCallback onProfile;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final session = ref.watch(authSessionProvider).valueOrNull;
    final scheme = Theme.of(context).colorScheme;
    final name = session?.displayName ?? 'Mon compte';
    PopupMenuItem<_AccountChoice> item(
            _AccountChoice value, IconData icon, String label) =>
        PopupMenuItem(
            value: value,
            child: Row(children: [
              Icon(icon, size: 20),
              const SizedBox(width: 12),
              Flexible(child: Text(label)),
            ]));
    return PopupMenuButton<_AccountChoice>(
      tooltip: 'Mon compte',
      position: PopupMenuPosition.over,
      onSelected: (choice) => switch (choice) {
        _AccountChoice.profile => onProfile(),
        _AccountChoice.preferences =>
          context.push('/revision/planning-settings'),
        _AccountChoice.security => context.push('/security'),
        _AccountChoice.spaces => context.push('/campus'),
        _AccountChoice.signOut => signOut(context, ref),
        _AccountChoice.signIn => context.push('/login'),
      },
      itemBuilder: (_) => [
        item(_AccountChoice.profile, Icons.person_outline_rounded,
            'Mon profil'),
        item(_AccountChoice.preferences, Icons.tune_rounded, 'Préférences'),
        if (session != null) ...[
          item(_AccountChoice.security, Icons.security_outlined,
              'Mot de passe et sécurité'),
          item(_AccountChoice.spaces, Icons.account_balance_outlined,
              'Mon université'),
          const PopupMenuDivider(),
          item(_AccountChoice.signOut, Icons.logout_rounded, 'Se déconnecter'),
        ] else
          item(_AccountChoice.signIn, Icons.login_rounded, 'Se connecter'),
      ],
      child: Container(
        width: extended ? 196 : 56,
        padding: const EdgeInsets.all(8),
        decoration: BoxDecoration(
          color: selected
              ? scheme.primaryContainer
              : scheme.surfaceContainerHighest.withValues(alpha: .5),
          borderRadius: BorderRadius.circular(EduNovaRadius.md),
        ),
        child: Row(mainAxisAlignment: MainAxisAlignment.center, children: [
          CircleAvatar(
              radius: 18,
              backgroundColor: scheme.primary,
              foregroundColor: scheme.onPrimary,
              child: session == null || name.isEmpty
                  ? const Icon(Icons.person_rounded, size: 20)
                  : Text(name.characters.first.toUpperCase())),
          if (extended) ...[
            const SizedBox(width: 10),
            Expanded(
                child: Text(name,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontWeight: FontWeight.w700))),
            const Icon(Icons.unfold_more_rounded, size: 18),
          ],
        ]),
      ),
    );
  }
}
