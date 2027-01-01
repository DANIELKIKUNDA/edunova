import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/di/providers.dart';
import '../../campus/presentation/campus_page.dart';
import '../infrastructure/campus_launch_preference.dart';

final campusLaunchPreferenceProvider = Provider<CampusLaunchPreference>(
  (ref) => CampusLaunchPreference(sessions: ref.watch(sessionStoreProvider)),
);

final prefersCampusLaunchProvider = FutureProvider.autoDispose<bool>(
  (ref) => ref.watch(campusLaunchPreferenceProvider).prefersCampus(),
);

/// Where someone without a personal path starts: straight into the only
/// institution where they work or study, or the list when there are several.
/// Only a choice of page: each page still checks the rights with the server.
final campusLandingProvider = FutureProvider.autoDispose<String?>((ref) async {
  final preferred = await ref.watch(prefersCampusLaunchProvider.future);
  try {
    final rows = await ref
        .watch(campusMembershipsProvider.future)
        .timeout(const Duration(seconds: 8));
    final active = [
      for (final row in rows)
        if (row case {
          'membership': {'state': 'active'},
          'institution': {'state': 'active', 'id': final String id}
        })
          id
    ];
    if (active.isNotEmpty) {
      // Next time without a connection, still not the student form.
      await ref.read(campusLaunchPreferenceProvider).chooseCampus();
      return active.length == 1
          ? '/campus/workspace/${Uri.encodeComponent(active.single)}'
          : '/campus';
    }
  } catch (_) {
    // No connection: the choice already made on this device decides.
  }
  return preferred ? '/campus' : null;
});
