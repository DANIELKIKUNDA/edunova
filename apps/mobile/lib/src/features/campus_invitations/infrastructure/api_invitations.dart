import 'package:dio/dio.dart';

import '../../../core/network/api_client.dart';
import '../../identity/application/identity_repository.dart';
import '../../identity/infrastructure/secure_session_store.dart';
import '../../university_pedagogy/application/teaching_ports.dart';
import '../application/invitation_ports.dart';
import '../domain/invitation.dart';

typedef _Json = Map<String, dynamic>;
_Json _row(Object? raw) => Map<String, dynamic>.from(raw as Map);

PendingInvitation _invitation(_Json x) => PendingInvitation(
    id: x['id'] as String,
    contact: x['contact'] as String,
    role: x['role'] as String,
    unitId: x['unit_id'] as String?,
    expiresAt: DateTime.parse(x['expires_at'] as String),
    version: x['row_version'] as int,
    expired: x['expired'] == true);

class ApiInvitations implements InvitationReadPort, InvitationCommandPort {
  const ApiInvitations(this.api, this.identity);
  final ApiClient api;
  final IdentityRepository identity;

  @override
  Future<InvitationBoard> board(String institution) async {
    final pending = await _call('GET', '${_of(institution)}/invitations');
    final units = await _call('GET', '${_of(institution)}/units');
    return InvitationBoard([
      for (final x in pending as List) _invitation(_row(x))
    ], [
      for (final x in units as List)
        InvitationUnit(x['id'] as String, x['name'] as String)
    ]);
  }

  @override
  Future<List<SentInvitation>> invite(String institution, List<String> contacts,
      String role, String? unitId) async {
    final sent = await _call('POST', '${_of(institution)}/invitations', {
      'contacts': contacts,
      'role': role,
      if (unitId != null) 'unit_id': unitId
    });
    return [
      for (final x in sent as List)
        SentInvitation(_invitation(_row(x)), x['code'] as String)
    ];
  }

  @override
  Future<void> cancel(String institution, PendingInvitation invitation) =>
      _call(
          'POST',
          '${_of(institution)}/invitations/${_id(invitation.id)}/cancel',
          {'expected_version': invitation.version});

  @override
  Future<InvitationPreview> preview(String code) async {
    final x = _row(await _call(
        'POST', '/v1/campus/invitations/preview', {'code': code}));
    return InvitationPreview(
        institution: x['institution'] as String,
        role: x['role'] as String,
        contact: x['contact'] as String,
        forMe: x['for_me'] == true);
  }

  @override
  Future<String> accept(String code) async => _row(await _call(
          'POST', '/v1/campus/invitations/accept', {'code': code}))[
      'institution_id'] as String;

  String _of(String i) => '/v1/campus/institutions/${_id(i)}';
  String _id(String id) {
    if (!RegExp(r'^[a-zA-Z0-9_-]{1,128}$').hasMatch(id)) {
      throw const TeachingFailure('forbidden');
    }
    return id;
  }

  Future<dynamic> _call(String method, String path, [_Json? body]) async {
    final revision = SecureSessionStore.sessionRevision;
    try {
      var session = await identity.currentSession();
      if (session == null) throw const TeachingFailure('forbidden');
      if (session.accessExpired) session = await identity.refresh();
      final response = await api.dio.request<dynamic>(path,
          data: body,
          options: Options(method: method, headers: {
            'Authorization': 'Bearer ${session.accessToken}',
            'Cache-Control': 'no-store',
          }));
      if (revision != SecureSessionStore.sessionRevision) {
        throw const TeachingFailure('forbidden');
      }
      return response.data;
    } on DioException catch (error) {
      final status = error.response?.statusCode, data = error.response?.data;
      final detail = data is Map ? '${data['detail']}' : '';
      if (detail.startsWith('campus_invitation_') ||
          detail == 'campus_member_already_active') {
        throw TeachingFailure(detail);
      }
      throw TeachingFailure(switch (status) {
        401 || 403 => 'forbidden',
        409 => 'conflict',
        429 => 'too_many',
        null || >= 500 => 'network',
        _ => 'refused',
      });
    }
  }
}
