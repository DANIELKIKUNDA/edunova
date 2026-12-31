import '../domain/campus_workspace.dart';

/// Read port for the online institutional membership projection.
/// Implementations must not fall back to a cached permission snapshot.
abstract interface class CampusWorkspaceReadPort {
  Future<CampusWorkspace> load(String institutionId);
}

enum CampusWorkspaceFailure { authentication, forbidden, unavailable }

class CampusWorkspaceException implements Exception {
  const CampusWorkspaceException(this.failure);
  final CampusWorkspaceFailure failure;
}

/// CQRS query. Does not modify membership, entitlement, or campus records.
class LoadCampusWorkspace {
  const LoadCampusWorkspace(this.readPort);
  final CampusWorkspaceReadPort readPort;

  Future<CampusWorkspace> call(String institutionId) async {
    if (!RegExp(r'^[a-zA-Z0-9_-]{1,128}$').hasMatch(institutionId)) {
      throw const CampusWorkspaceException(CampusWorkspaceFailure.forbidden);
    }
    final workspace = await readPort.load(institutionId);
    if (workspace.institutionId != institutionId || !workspace.hasValidScope) {
      throw const CampusWorkspaceException(CampusWorkspaceFailure.forbidden);
    }
    return workspace;
  }
}
