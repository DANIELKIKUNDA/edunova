import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/di/providers.dart';
import '../../../shared/presentation/widgets/brand.dart';

class LoginPage extends ConsumerStatefulWidget {
  const LoginPage({super.key});
  @override ConsumerState<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends ConsumerState<LoginPage> {
  final login = TextEditingController();
  final password = TextEditingController();
  bool loading = false;
  bool hidden = true;
  String? error;

  @override
  void dispose() { login.dispose(); password.dispose(); super.dispose(); }

  Future<void> submit() async {
    setState(() { loading = true; error = null; });
    try {
      await ref.read(identityRepositoryProvider).login(login: login.text.trim(), password: password.text, deviceName: 'EduNova');
      ref.invalidate(authSessionProvider);
      if (mounted) {
        if (context.canPop()) {
          context.pop(true);
        } else {
          context.go('/bootstrap');
        }
      }
    } catch (_) {
      if (mounted) setState(() => error = 'Connexion impossible. Vérifie tes identifiants et la connexion.');
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(backgroundColor: Colors.transparent),
    body: SafeArea(
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 480),
          child: ListView(padding: const EdgeInsets.fromLTRB(24, 0, 24, 20), children: [
            const Appear(child: BrandHeader()),
            const SizedBox(height: 28),
            Text('Retrouve ton EduNova', textAlign: TextAlign.center, style: Theme.of(context).textTheme.headlineSmall),
            const SizedBox(height: 6),
            const Text('Connecte-toi pour reprendre là où tu t’es arrêté.', textAlign: TextAlign.center),
            const SizedBox(height: 24),
            Appear(order: 2, child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              TextField(controller: login, keyboardType: TextInputType.emailAddress, textInputAction: TextInputAction.next, decoration: const InputDecoration(labelText: 'Téléphone ou e-mail', prefixIcon: Icon(Icons.person_outline_rounded))),
              const SizedBox(height: 14),
              TextField(
                controller: password,
                obscureText: hidden,
                textInputAction: TextInputAction.done,
                onSubmitted: (_) { if (!loading) submit(); },
                decoration: InputDecoration(
                  labelText: 'Mot de passe',
                  prefixIcon: const Icon(Icons.lock_outline_rounded),
                  suffixIcon: IconButton(
                    tooltip: hidden ? 'Afficher le mot de passe' : 'Masquer le mot de passe',
                    onPressed: () => setState(() => hidden = !hidden),
                    icon: Icon(hidden ? Icons.visibility_outlined : Icons.visibility_off_outlined),
                  ),
                ),
              ),
              // Its own semantics node, so screen readers announce a refused sign-in.
              if (error != null) Padding(padding: const EdgeInsets.only(top: 12), child: Semantics(container: true, liveRegion: true, child: Text(error!, style: TextStyle(color: Theme.of(context).colorScheme.error)))),
              const SizedBox(height: 22),
              FilledButton.icon(onPressed: loading ? null : submit, icon: loading ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.login_rounded), label: const Padding(padding: EdgeInsets.symmetric(vertical: 13), child: Text('Se connecter'))),
              const SizedBox(height: 8),
              TextButton(onPressed: () => context.push('/recovery'), child: const Text('Mot de passe oublié ?')),
              TextButton(onPressed: () => context.push('/register'), child: const Text('Créer un compte EduNova')),
              TextButton(onPressed: () => context.push('/claim'), child: const Text('J’ai un code d’étudiant')),
            ])),
            const SizedBox(height: 24),
            const BrandSignature(),
          ]),
        ),
      ),
    ),
  );
}
