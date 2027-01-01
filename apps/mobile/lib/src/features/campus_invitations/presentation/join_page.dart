import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/di/providers.dart';
import '../../../shared/presentation/widgets/brand.dart';
import '../../campus/presentation/campus_membership_actions.dart';
import '../../profile/presentation/account_menu.dart';
import '../domain/invitation.dart';
import 'invitation_providers.dart';

/// Where an invitation link or code leads, signed in or not.
class JoinPage extends ConsumerStatefulWidget {
  const JoinPage({super.key, this.code});
  final String? code;
  @override
  ConsumerState<JoinPage> createState() => _JoinPageState();
}

class _JoinPageState extends ConsumerState<JoinPage> {
  late final _code = TextEditingController(text: widget.code);
  InvitationPreview? _preview;
  bool? _signedIn;
  bool _busy = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _start();
  }

  @override
  void dispose() {
    _code.dispose();
    super.dispose();
  }

  Future<void> _start() async {
    final waiting = ref.read(waitingCodeProvider);
    var signedIn = false;
    try {
      if (_code.text.isNotEmpty) {
        await waiting.keep(_code.text);
      } else {
        _code.text = await waiting.read() ?? '';
      }
    } catch (_) {
      // The code can still be typed again.
    }
    try {
      signedIn =
          await ref.read(identityRepositoryProvider).currentSession() != null;
    } catch (_) {
      // An unreadable session: the person signs in again.
    }
    if (!mounted) return;
    setState(() {
      _signedIn = signedIn;
      _busy = false;
    });
    if (signedIn && _code.text.isNotEmpty) await _look();
  }

  Future<void> _run(Future<void> Function() work) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await work();
    } catch (error) {
      if (mounted) setState(() => _error = invitationError(error));
    }
    if (mounted) setState(() => _busy = false);
  }

  Future<void> _look() => _run(() async {
        _preview = null;
        final found =
            await ref.read(invitationReadProvider).preview(_code.text.trim());
        if (mounted) setState(() => _preview = found);
      });

  Future<void> _join() => _run(() async {
        final institution =
            await ref.read(invitationCommandProvider).accept(_code.text.trim());
        await ref.read(waitingCodeProvider).forget();
        if (mounted) {
          context.go('/campus/workspace/${Uri.encodeComponent(institution)}');
        }
      });

  Future<void> _later() async {
    await ref.read(waitingCodeProvider).forget();
    if (mounted) context.go('/bootstrap');
  }

  @override
  Widget build(BuildContext context) {
    final preview = _preview;
    return Scaffold(
      appBar: AppBar(title: const Text('Rejoindre un établissement')),
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: ListView(padding: const EdgeInsets.all(24), children: [
              const BrandHeader(size: 76, slogan: false),
              const SizedBox(height: 24),
              if (_signedIn == null)
                const LinearProgressIndicator()
              else if (_signedIn == false)
                ..._signIn()
              else if (preview == null)
                ..._ask()
              else
                ..._answer(preview),
              if (_error != null) ...[
                const SizedBox(height: 16),
                Text(_error!,
                    style:
                        TextStyle(color: Theme.of(context).colorScheme.error)),
              ],
            ]),
          ),
        ),
      ),
    );
  }

  Widget _title(String text) => Text(text,
      textAlign: TextAlign.center,
      style: Theme.of(context)
          .textTheme
          .headlineSmall
          ?.copyWith(fontWeight: FontWeight.w800));

  List<Widget> _signIn() => [
        _title('Vous êtes invité'),
        const SizedBox(height: 8),
        const Text(
            'Utilisez l’adresse ou le numéro qui a reçu l’invitation.',
            textAlign: TextAlign.center),
        const SizedBox(height: 24),
        FilledButton(
            onPressed: () => context.go('/register'),
            child: const Text('Créer mon compte')),
        const SizedBox(height: 8),
        OutlinedButton(
            onPressed: () => context.go('/login'),
            child: const Text('J’ai déjà un compte')),
      ];

  List<Widget> _ask() => [
        _title('Votre code d’invitation'),
        const SizedBox(height: 16),
        TextField(
            controller: _code,
            textCapitalization: TextCapitalization.characters,
            onSubmitted: (_) => _look(),
            decoration: const InputDecoration(
                labelText: 'Code', hintText: 'ABCD-EFGH-JKLM')),
        const SizedBox(height: 16),
        FilledButton(
            onPressed: _busy
                ? null
                : () => _code.text.trim().length < 8
                    ? setState(() => _error = 'Écrivez le code complet.')
                    : _look(),
            child: Text(_busy ? 'Vérification…' : 'Continuer')),
        TextButton(onPressed: _busy ? null : _later, child: const Text('Plus tard')),
      ];

  List<Widget> _answer(InvitationPreview preview) => [
        _title(preview.institution),
        const SizedBox(height: 8),
        Text('vous invite comme ${campusRoleLabel(preview.role)}.',
            textAlign: TextAlign.center),
        const SizedBox(height: 24),
        if (preview.forMe)
          FilledButton(
              onPressed: _busy ? null : _join,
              child: Text(_busy ? 'Un instant…' : 'Rejoindre'))
        else ...[
          Text(
              'Cette invitation est pour ${preview.contact}. Vous êtes connecté avec un autre compte.',
              textAlign: TextAlign.center),
          const SizedBox(height: 16),
          FilledButton(
              onPressed: () => signOut(context, ref),
              child: const Text('Changer de compte')),
        ],
        TextButton(onPressed: _busy ? null : _later, child: const Text('Plus tard')),
      ];
}
