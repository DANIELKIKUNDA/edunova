import '../domain/campus_directory.dart';
import '../domain/campus_workspace.dart';
import 'load_campus_workspace.dart';

/// Read-only port. No membership mutation capability in this interface.
abstract interface class CampusDirectoryReadPort {
  Future<CampusDirectory> loadDirectory(String institutionId);
}

/// The auditor's directory screen has a separate query boundary from the
/// administration editor; this does not replace server authorization.
class LoadCampusDirectory {
  const LoadCampusDirectory(this.readPort);
  final CampusDirectoryReadPort readPort;

  Future<CampusDirectory> call(String institutionId) async {
    if (!RegExp(r'^[a-zA-Z0-9_-]{1,128}$').hasMatch(institutionId)) {
      throw const CampusWorkspaceException(CampusWorkspaceFailure.forbidden);
    }
    final directory = await readPort.loadDirectory(institutionId);
    if (directory.workspace.institutionId != institutionId ||
        !(directory.workspace.permissions?.contains('members.view') ??
            directory.workspace.role == CampusWorkspaceRole.auditor)) {
      throw const CampusWorkspaceException(CampusWorkspaceFailure.forbidden);
    }
    return directory;
  }
}
