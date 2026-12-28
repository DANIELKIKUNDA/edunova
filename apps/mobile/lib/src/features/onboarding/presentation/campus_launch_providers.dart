import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/di/providers.dart';
import '../infrastructure/campus_launch_preference.dart';

final campusLaunchPreferenceProvider = Provider<CampusLaunchPreference>(
  (ref) => CampusLaunchPreference(sessions: ref.watch(sessionStoreProvider)),
);

final prefersCampusLaunchProvider = FutureProvider.autoDispose<bool>(
  (ref) => ref.watch(campusLaunchPreferenceProvider).prefersCampus(),
);
