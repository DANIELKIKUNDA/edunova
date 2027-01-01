import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/di/providers.dart';
import '../../../shared/presentation/widgets/brand.dart';
import '../application/student_list_ports.dart';
import '../domain/student_list.dart';
import 'student_list_providers.dart';

/// A student enrolled by the institution takes possession of the account:
/// the code from the slip, then an address and a password of their own.
class ClaimPage extends ConsumerStatefulWidget {
  const ClaimPage({super.key});
  @override
  ConsumerState<ClaimPage> createState() => _ClaimPageState();
}

class _ClaimPageState extends ConsumerState<ClaimPage> {
  final _code = TextEditingController(),
      _login = TextEditingController(),
      _password = TextEditingController();
  AccountToClaim? _account;
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _code.dispose();
    _login.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _run(Future<void> Function() work) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await work();
    } on ClaimFailure catch (failure) {
      if (mounted) setState(() => _error = failure.message);
    }
    if (mounted) setState(() => _busy = false);
  }

  Future<void> _look() => _run(() async {
        if (_code.text.trim().length < 8) {
          throw const ClaimFailure('account_claim_not_found');
        }
        final account =
            await ref.read(accountClaimsProvider).preview(_code.text.trim());
        if (mounted) setState(() => _account = account);
      });

  Future<void> _activate() => _run(() async {
        final login = _login.text.trim();
        await ref
            .read(accountClaimsProvider)
            .accept(_code.text.trim(), login, _password.text);
        try {
          await ref.read(identityRepositoryProvider).login(
              login: login, password: _password.text, deviceName: 'EduNova');
        } catch (_) {
          // Activated all the same: the sign-in screen takes over.
          if (mounted) context.go('/login');
          return;
        }
        ref.invalidate(authSessionProvider);
        if (mounted) context.go('/bootstrap');
      });

  @override
  Widget build(BuildContext context) => Scaffold(
      appBar: AppBar(title: const Text('Activer mon compte')),
      body: SafeArea(
          child: Center(
              child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 480),
                  child: ListView(padding: const EdgeInsets.all(24), children: [
                    const BrandHeader(size: 76, slogan: false),
                    const SizedBox(height: 24),
                    ..._account == null ? _askCode() : _askLogin(_account!),
                    if (_error != null) ...[
                      const SizedBox(height: 16),
                      Semantics(
                          container: true,
                          liveRegion: true,
                          child: Text(_error!,
                              style: TextStyle(
                                  color: Theme.of(context).colorScheme.error))),
                    ],
                  ])))));

  Widget _title(String text) => Text(text,
      textAlign: TextAlign.center,
      style: Theme.of(context)
          .textTheme
          .headlineSmall
          ?.copyWith(fontWeight: FontWeight.w800));

  List<Widget> _askCode() => [
        _title('Votre code d’étudiant'),
        const SizedBox(height: 8),
        const Text('Il est sur le papier remis par votre établissement.',
            textAlign: TextAlign.center),
        const SizedBox(height: 20),
        TextField(
            controller: _code,
            textCapitalization: TextCapitalization.characters,
            autocorrect: false,
            onSubmitted: (_) => _look(),
            decoration: const InputDecoration(
                labelText: 'Code', hintText: 'ABCD-EFGH-JKLM')),
        const SizedBox(height: 16),
        FilledButton(
            onPressed: _busy ? null : _look,
            child: Text(_busy ? 'Vérification…' : 'Continuer')),
      ];

  List<Widget> _askLogin(AccountToClaim account) => [
        _title(account.name),
        const SizedBox(height: 8),
        Text(account.openedBy, textAlign: TextAlign.center),
        const SizedBox(height: 20),
        TextField(
            controller: _login,
            keyboardType: TextInputType.emailAddress,
            autocorrect: false,
            decoration: const InputDecoration(
                labelText: 'Téléphone ou e-mail',
                helperText: 'Il vous servira à vous connecter.')),
        const SizedBox(height: 12),
        TextField(
            controller: _password,
            obscureText: true,
            onSubmitted: (_) => _activate(),
            decoration: const InputDecoration(
                labelText: 'Mot de passe · 8 caractères minimum')),
        const SizedBox(height: 16),
        FilledButton(
            onPressed: _busy ? null : _activate,
            child: Text(_busy ? 'Un instant…' : 'Activer mon compte')),
        TextButton(
            onPressed: _busy
                ? null
                : () => setState(() {
                      _account = null;
                      _error = null;
                    }),
            child: const Text('Ce n’est pas moi')),
      ];
}
