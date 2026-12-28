import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/di/providers.dart';
import '../application/load_campus_directory.dart';
import '../application/load_campus_workspace.dart';
import '../infrastructure/api_campus_directory_reader.dart';
import '../infrastructure/api_campus_workspace_reader.dart';

final campusWorkspaceReadPortProvider = Provider<CampusWorkspaceReadPort>(
  (ref) => ApiCampusWorkspaceReader(
    gateway: ref.watch(campusIntelligenceGatewayProvider),
    identity: ref.watch(identityRepositoryProvider),
  ),
);

final campusWorkspaceQueryProvider = Provider<LoadCampusWorkspace>(
  (ref) => LoadCampusWorkspace(ref.watch(campusWorkspaceReadPortProvider)),
);

final campusDirectoryQueryProvider = Provider<LoadCampusDirectory>(
  (ref) => LoadCampusDirectory(ApiCampusDirectoryReader(
    gateway: ref.watch(campusIntelligenceGatewayProvider),
    workspaceReadPort: ref.watch(campusWorkspaceReadPortProvider),
  )),
);
