import 'package:dio/dio.dart';

import '../../../core/network/api_client.dart';
import '../../identity/application/identity_repository.dart';
import '../../identity/infrastructure/secure_session_store.dart';
import '../../university_pedagogy/application/teaching_ports.dart';
import '../application/student_overview_ports.dart';
import '../domain/student_overview.dart';

typedef OverviewJson = Map<String, dynamic>;
OverviewJson _row(Object? raw) => Map<String, dynamic>.from(raw as Map);
List<OverviewJson> _rows(Object? raw) => (raw as List).map(_row).toList();
double? _number(Object? raw) => (raw as num?)?.toDouble();

class ApiStudentOverview implements StudentOverviewReadPort {
  const ApiStudentOverview(this.api, this.identity);
  final ApiClient api;
  final IdentityRepository identity;

  @override
  Future<StudentSearchResult> search(String institution, String text) async {
    final raw = await _get(_students(institution), {'q': text.trim()});
    return StudentSearchResult(_rows(raw['students']).map(_card).toList(),
        truncated: raw['truncated'] == true);
  }

  @override
  Future<StudentOverview> overview(String institution, String student) async =>
      studentOverviewFrom(
          await _get('${_students(institution)}/${_id(student)}'));

  @override
  Future<StudentOverview> mine(String institution) async =>
      studentOverviewFrom(await _get('${_students(institution)}/me'));

  String _students(String institution) =>
      '/v1/student-overview/institutions/${_id(institution)}/students';

  String _id(String id) {
    if (!RegExp(r'^[a-zA-Z0-9_-]{1,128}$').hasMatch(id)) {
      throw const TeachingFailure('forbidden');
    }
    return id;
  }

  /// A file never outlives the session that asked for it.
  Future<OverviewJson> _get(String path, [OverviewJson? query]) async {
    final revision = SecureSessionStore.sessionRevision;
    try {
      var session = await identity.currentSession();
      if (session == null) throw const TeachingFailure('forbidden');
      final account = session.accountId;
      if (session.accessExpired) session = await identity.refresh();
      final response = await api.dio.get<dynamic>(path,
          queryParameters: query,
          options: Options(headers: {
            'Authorization': 'Bearer ${session.accessToken}',
            'Cache-Control': 'no-store',
          }));
      if ((await identity.currentSession())?.accountId != account ||
          revision != SecureSessionStore.sessionRevision) {
        throw const TeachingFailure('forbidden');
      }
      return _row(response.data);
    } on DioException catch (error) {
      final status = error.response?.statusCode;
      throw TeachingFailure(status == 401 || status == 403
          ? 'forbidden'
          : status == null || status >= 500
              ? 'network'
              : 'refused');
    }
  }
}

StudentCard _card(OverviewJson x) => StudentCard(
    id: x['id'] as String,
    name: x['name'] as String,
    matricule: x['matricule'] as String,
    state: x['state'] as String,
    cohort: x['cohort'] as String?);

List<AttentionPoint> attentionPointsFrom(Object? raw) => _rows(raw)
    .map((p) => AttentionPoint(p['code'] as String,
        blocking: p['blocking'] == true,
        dueOn: p['due_on'] as String?,
        label: p['label'] as String?,
        blocks: [...?(p['blocks'] as List?)?.cast<String>()]))
    .toList();

StudentOverview studentOverviewFrom(OverviewJson x) {
  final contacts = x['contacts'] == null ? null : _row(x['contacts']);
  final academics = x['academics'] == null ? null : _row(x['academics']);
  final finance = x['finance'] == null ? null : _row(x['finance']);
  List<OverviewLine>? lines(String section, String kind, String at) =>
      x[section] == null
          ? null
          : _rows(x[section])
              .map((r) => OverviewLine(r[kind] as String, r[at] as String,
                  title: (r['subject'] ?? r['title']) as String?,
                  state: r['state'] as String?))
              .toList();
  return StudentOverview(
      student: _card(_row(x['student'])),
      attention: attentionPointsFrom(x['attention']),
      registrations: _rows(x['registrations'])
          .map((r) => OverviewRegistration(r['state'] as String,
              year: r['year'] as String?, cohort: r['cohort'] as String?))
          .toList(),
      phone: contacts?['phone'] as String?,
      email: contacts?['email'] as String?,
      academics: academics == null ? null : _academics(academics),
      attendancePercent: x['attendance_percent'] as int?,
      finance: finance == null
          ? null
          : OverviewFinance(
              upToDate: finance['up_to_date'] == true,
              balances: finance['balances'] == null
                  ? null
                  : _rows(finance['balances']).map(_balance).toList()),
      requests: lines('requests', 'kind', 'created_at'),
      documents: lines('documents', 'kind', 'issued_at'),
      history: lines('history', 'event_type', 'created_at'));
}

OverviewAcademics _academics(OverviewJson x) {
  final progress = _row(x['progress']);
  return OverviewAcademics(
      _number(progress['earned'])!,
      _number(progress['total'])!,
      _rows(x['courses'])
          .map((c) => OverviewCourse(
              title: c['title'] as String,
              semester: c['semester'] as int?,
              state: c['state'] as String,
              credits: _number(c['credits']),
              percent: _number(c['percent'])))
          .toList(),
      marksHidden: x['marks_hidden'] == true);
}

OverviewBalance _balance(OverviewJson b) => OverviewBalance(
    b['currency'] as String,
    b['charged_minor'] as int,
    b['paid_minor'] as int,
    b['remaining_minor'] as int,
    b['overdue_minor'] as int);
