import 'package:dio/dio.dart';

import '../../campus_intelligence/infrastructure/campus_intelligence_gateway.dart';
import '../../identity/application/identity_repository.dart';
import '../../identity/infrastructure/secure_session_store.dart';
import '../application/load_campus_workspace.dart';
import '../domain/campus_workspace.dart';

/// Fetch through the existing authenticated, no-store Campus gateway.
/// Verify ownership before AND after the call. The server-provided member
/// account must match the still-current local account; changes or ambiguous
/// membership responses fail closed. Nothing is persisted to disk.
class ApiCampusWorkspaceReader implements CampusWorkspaceReadPort {
  const ApiCampusWorkspaceReader({
    required this.gateway,
    required this.identity,
    this.clock = DateTime.now,
    this.sessionRevision = _currentRevision,
  });

  final CampusIntelligenceGateway gateway;
  final IdentityRepository identity;
  final DateTime Function() clock;
  final int Function() sessionRevision;

  static int _currentRevision() => SecureSessionStore.sessionRevision;

  @override
  Future<CampusWorkspace> load(String institutionId) async {
    try {
      final revision = sessionRevision();
      final before = await identity.currentSession();
      if (before == null || revision != sessionRevision()) {
        throw const CampusWorkspaceException(
          CampusWorkspaceFailure.authentication,
        );
      }
      final rows = await gateway.institutions();
      final after = await identity.currentSession();
      if (after == null ||
          after.accountId != before.accountId ||
          revision != sessionRevision()) {
        throw const CampusWorkspaceException(
          CampusWorkspaceFailure.authentication,
        );
      }
      final matches = rows
          .where((row) {
            final institution = row['institution'];
            return institution is Map && institution['id'] == institutionId;
          })
          .toList(growable: false);
      if (matches.length != 1) {
        throw const CampusWorkspaceException(CampusWorkspaceFailure.forbidden);
      }
      final institution = matches.single['institution'];
      final membership = matches.single['membership'];
      if (institution is! Map ||
          membership is! Map ||
          institution['state'] != 'active' ||
          membership['state'] != 'active' ||
          membership['account_id'] != after.accountId) {
        throw const CampusWorkspaceException(CampusWorkspaceFailure.forbidden);
      }
      final role = CampusWorkspaceRole.fromWire(membership['role']);
      final name = institution['name'];
      final unitId = membership['unit_id'];
      if (role == null ||
          name is! String ||
          name.trim().isEmpty ||
          (unitId != null &&
              (unitId is! String ||
                  !RegExp(r'^[a-zA-Z0-9_-]{1,128}$').hasMatch(unitId)))) {
        throw const CampusWorkspaceException(CampusWorkspaceFailure.forbidden);
      }
      return CampusWorkspace(
        institutionId: institutionId,
        institutionName: name,
        accountId: after.accountId,
        role: role,
        unitId: unitId as String?,
        verifiedAt: clock().toLocal(),
        sessionRevision: revision,
        titles: [...?(membership['titles'] as List?)?.cast<String>()],
        permissions: (membership['permissions'] as List?)
            ?.cast<String>()
            .toSet(),
      );
    } on CampusWorkspaceException {
      rethrow;
    } on DioException catch (error) {
      throw CampusWorkspaceException(switch (error.response?.statusCode) {
        401 => CampusWorkspaceFailure.authentication,
        403 || 404 => CampusWorkspaceFailure.forbidden,
        _ => CampusWorkspaceFailure.unavailable,
      });
    } catch (_) {
      // Do not expose raw network payloads, tokens or institution identifiers.
      throw const CampusWorkspaceException(CampusWorkspaceFailure.unavailable);
    }
  }
}
