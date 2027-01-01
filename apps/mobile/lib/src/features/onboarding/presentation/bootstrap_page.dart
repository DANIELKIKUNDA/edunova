import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/di/providers.dart';
import '../../../shared/presentation/widgets/brand.dart';
import '../../campus_invitations/presentation/invitation_providers.dart';
import 'campus_launch_providers.dart';

class BootstrapPage extends ConsumerWidget {
  const BootstrapPage({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    // Authenticate the installation owner before opening any shared SQLite
    // projection, downloaded file or background offline operation.
    final access = ref.watch(localAccessProvider);
    return access.when(
      loading: () => const _Splash(),
      // Secure storage failure or inconsistent ownership: the safe way out is
      // the sign-in screen, never a raw technical error.
      error: (_, __) => const _GoTo('/login'),
      data: (decision) => switch (decision) {
        LocalAccessDecision.authenticated => const _AuthorizedBootstrap(),
        // Private study data (profile, plan, documents) always belongs to an
        // identified account. A new installation therefore starts by signing
        // in or creating an account instead of opening private screens that
        // would refuse to load (`local_private_data_owner_unknown`).
        LocalAccessDecision.signInRequired => const _GoTo('/login'),
      },
    );
  }
}

/// What a launch may open before any private screen is built.
enum LocalAccessDecision { authenticated, signInRequired }

final localAccessProvider = FutureProvider.autoDispose<LocalAccessDecision>((ref) async {
  // Reading the session also pins ownership of a legacy installation, and
  // throws when the stored session belongs to another account than the data.
  final session = await ref.read(sessionStoreProvider).read();
  // A legacy cache without an owner is checked again at sign-in, where the
  // identity repository refuses to attach it to a different account.
  return session != null ? LocalAccessDecision.authenticated : LocalAccessDecision.signInRequired;
});

class _GoTo extends StatelessWidget {
  const _GoTo(this.location);
  final String location;
  @override
  Widget build(BuildContext context) {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (context.mounted) context.go(location);
    });
    return const _Splash();
  }
}

class _AuthorizedBootstrap extends ConsumerWidget {
  const _AuthorizedBootstrap();
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final profile = ref.watch(academicProfileProvider);
    return profile.when(
      data: (value) {
        // A real personal profile always takes precedence. Without one, the
        // user's account-owned Campus preference is only a route choice.
        // An invitation opened before signing in comes first.
        final invitation = ref.watch(waitingInvitationProvider);
        if (invitation.isLoading) return const _Splash();
        final landing = value == null ? ref.watch(campusLandingProvider) : null;
        if (landing?.isLoading == true) return const _Splash();
        final destination = (invitation.valueOrNull ?? '').isNotEmpty
            ? '/join'
            : value != null
            ? '/home'
            : landing?.valueOrNull ?? '/onboarding';
        WidgetsBinding.instance.addPostFrameCallback((_) {
          Future.microtask(() async { try { await ref.read(runDownloadQueueProvider).drain(limit: 2); } catch (_) {} });
          Future.microtask(() async { try { final day=await ref.read(engagementRepositoryProvider).recomputeToday(DateTime.now()); try{await ref.read(engagementRemoteGatewayProvider).syncDay(day);}catch(_){} ref.invalidate(localStreakProvider); } catch (_) {} });
          Future.microtask(() async { try { await ref.read(rescheduleLocalNotificationsProvider).run(); } catch (_) {} });
          if (!context.mounted) return;
          context.go(destination);
        });
        return const _Splash();
      },
      loading: () => const _Splash(),
      error: (error, _) {
        // The session can disappear between the access check and this read
        // (expired refresh token, logout on another screen): sign in again.
        final message = error.toString();
        if (message.contains('owner_unknown') || message.contains('requires_owner_authentication')) {
          return const _GoTo('/login');
        }
        return Scaffold(
          body: Center(
            child: Padding(
              padding: const EdgeInsets.all(24),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(Icons.error_outline_rounded, size: 52),
                  const SizedBox(height: 16),
                  const Text('Impossible d’ouvrir tes données.', style: TextStyle(fontWeight: FontWeight.w800)),
                  const SizedBox(height: 8),
                  const Text('Ferme puis rouvre EduNova. Si le problème continue, reconnecte-toi.', textAlign: TextAlign.center),
                  const SizedBox(height: 16),
                  FilledButton(onPressed: () => context.go('/login'), child: const Text('Se reconnecter')),
                ],
              ),
            ),
          ),
        );
      },
    );
  }
}

class _Splash extends StatelessWidget {
  const _Splash();

  @override
  Widget build(BuildContext context) {
    return const Scaffold(
      body: SafeArea(
        child: Column(children: [
          Spacer(),
          Appear(child: BrandHeader(size: 128)),
          SizedBox(height: 28),
          SizedBox(width: 140, child: LinearProgressIndicator(minHeight: 4, borderRadius: BorderRadius.all(Radius.circular(8)))),
          Spacer(),
          BrandSignature(),
          SizedBox(height: 18),
        ]),
      ),
    );
  }
}
