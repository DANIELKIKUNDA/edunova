import 'package:dio/dio.dart';

import '../../campus_intelligence/infrastructure/campus_intelligence_gateway.dart';
import '../application/load_campus_directory.dart';
import '../application/load_campus_workspace.dart';
import '../domain/campus_directory.dart';
import '../domain/campus_workspace.dart';

/// The membership directory is deliberately not cached. The server controls
/// which records are returned; a fresh workspace projection on both sides
/// of the directory request rejects revoked, wrong-account or stale-session
/// results before any rows reach the presentation layer.
class ApiCampusDirectoryReader implements CampusDirectoryReadPort {
  const ApiCampusDirectoryReader({
    required this.gateway,
    required this.workspaceReadPort,
  });

  final CampusIntelligenceGateway gateway;
  final CampusWorkspaceReadPort workspaceReadPort;

  @override
  Future<CampusDirectory> loadDirectory(String institutionId) async {
    try {
      final before = await workspaceReadPort.load(institutionId);
      if (before.institutionId != institutionId ||
          !LoadCampusDirectory.mayRead(before)) {
        throw const CampusWorkspaceException(CampusWorkspaceFailure.forbidden);
      }
      final rows = await gateway.members(institutionId);
      final after = await workspaceReadPort.load(institutionId);
      if (!before.sameAuthorization(after)) {
        throw const CampusWorkspaceException(CampusWorkspaceFailure.forbidden);
      }

      final members = <CampusDirectoryMember>[];
      final ids = <String>{};
      for (final row in rows) {
        final accountId = row['account_id'];
        final role = CampusWorkspaceRole.fromWire(row['role']);
        final state = CampusDirectoryMemberState.fromWire(row['state']);
        final unitId = row['unit_id'];
        if (accountId is! String ||
            !_validId(accountId) ||
            !ids.add(accountId) ||
            role == null ||
            state == null ||
            (unitId != null && (unitId is! String || !_validId(unitId)))) {
          throw const CampusWorkspaceException(
              CampusWorkspaceFailure.unavailable);
        }
        members.add(CampusDirectoryMember(
          accountId: accountId,
          role: role,
          state: state,
          unitId: unitId as String?,
          name: row['name'] is String ? row['name'] as String : null,
        ));
      }
      members.sort((a, b) => (a.name ?? a.accountId)
          .toLowerCase()
          .compareTo((b.name ?? b.accountId).toLowerCase()));
      return CampusDirectory(workspace: after, members: members);
    } on CampusWorkspaceException {
      rethrow;
    } on DioException catch (error) {
      throw CampusWorkspaceException(switch (error.response?.statusCode) {
        401 => CampusWorkspaceFailure.authentication,
        403 || 404 => CampusWorkspaceFailure.forbidden,
        _ => CampusWorkspaceFailure.unavailable,
      });
    } catch (_) {
      throw const CampusWorkspaceException(CampusWorkspaceFailure.unavailable);
    }
  }

  static bool _validId(String id) =>
      RegExp(r'^[a-zA-Z0-9_-]{1,128}$').hasMatch(id);
}
