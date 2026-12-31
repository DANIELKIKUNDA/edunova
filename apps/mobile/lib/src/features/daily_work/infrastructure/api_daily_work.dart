import 'package:dio/dio.dart';

import '../../../core/network/api_client.dart';
import '../../identity/application/identity_repository.dart';
import '../../identity/infrastructure/secure_session_store.dart';
import '../../university_pedagogy/application/teaching_ports.dart';
import '../../student_overview/infrastructure/api_student_overview.dart'
    show attentionPointsFrom;
import '../application/daily_work_ports.dart';
import '../domain/daily_work.dart';

typedef WorkJson = Map<String, dynamic>;
WorkJson _row(Object? raw) => Map<String, dynamic>.from(raw as Map);
List<WorkJson> _rows(Object? raw) => (raw as List).map(_row).toList();

class ApiDailyWork implements DailyWorkReadPort, HelpDeskCommandPort {
  const ApiDailyWork(this.api, this.identity);
  final ApiClient api;
  final IdentityRepository identity;

  @override
  Future<DayOfWork> today(String institution) async => dayOfWorkFrom(
      _row(await _call('GET', '${_work(institution)}/today')));

  @override
  Future<RequestQueue> requests(String institution) async {
    final x = _row(await _call('GET', '${_work(institution)}/requests'));
    return _queue(_row(x['counts']), x['items']);
  }

  @override
  Future<void> move(String institution, DeskRequest request, String state,
          String note) =>
      _call('POST', '${_request(institution, request)}/transition',
          {'state': state, 'expected_version': request.version, 'note': note});

  @override
  Future<void> answer(String institution, DeskRequest request, String note) =>
      _call('POST', '${_request(institution, request)}/settle',
          {'expected_version': request.version, 'note': note});

  @override
  Future<void> issueDocument(
          String institution, DeskRequest request, String title) =>
      _call(
          'POST',
          '/v1/official-documents/institutions/${_id(institution)}/requests/${_id(request.id)}/issue',
          {'title': title});

  String _work(String i) => '/v1/daily-work/institutions/${_id(i)}';
  String _request(String i, DeskRequest r) =>
      '/v1/service-desk/institutions/${_id(i)}/requests/${_id(r.id)}';

  String _id(String id) {
    if (!RegExp(r'^[a-zA-Z0-9_-]{1,128}$').hasMatch(id)) {
      throw const TeachingFailure('forbidden');
    }
    return id;
  }

  Future<dynamic> _call(String method, String path, [WorkJson? body]) async {
    final revision = SecureSessionStore.sessionRevision;
    try {
      var session = await identity.currentSession();
      if (session == null) throw const TeachingFailure('forbidden');
      final account = session.accountId;
      if (session.accessExpired) session = await identity.refresh();
      final response = await api.dio.request<dynamic>(path,
          data: body,
          options: Options(method: method, headers: {
            'Authorization': 'Bearer ${session.accessToken}',
            'Cache-Control': 'no-store',
          }));
      if ((await identity.currentSession())?.accountId != account ||
          revision != SecureSessionStore.sessionRevision) {
        throw const TeachingFailure('forbidden');
      }
      return response.data;
    } on DioException catch (error) {
      final status = error.response?.statusCode, data = error.response?.data;
      final detail = data is Map ? '${data['detail']}' : '';
      throw TeachingFailure(switch (status) {
        401 || 403 => 'forbidden',
        409 => 'conflict',
        null || >= 500 => 'network',
        _ when detail.contains('concurrent') => 'conflict',
        _ when detail.startsWith('student_hold_') => 'student_hold',
        _ when detail.contains('template_required') => 'document_template',
        _ => 'refused',
      });
    }
  }
}

DayOfWork dayOfWorkFrom(WorkJson x) {
  WorkJson? part(String key) => x[key] == null ? null : _row(x[key]);
  final learning = part('learning'),
      teaching = part('teaching'),
      admissions = part('admissions'),
      requests = part('requests'),
      registrations = part('registrations'),
      followUp = part('follow_up');
  return DayOfWork(
      learning: learning == null ? null : _learning(learning),
      teaching: teaching == null ? null : _teaching(teaching),
      admissions: admissions == null
          ? null
          : AdmissionWork(admissions['to_check'] as int,
              admissions['to_decide'] as int, admissions['oldest_days'] as int?),
      requests: requests == null ? null : _queue(requests, requests['items']),
      registrations: registrations == null
          ? null
          : RegistrationWork(
              registrations['missing'] as int,
              _rows(registrations['cohorts'])
                  .map((c) => CohortRegistrations(c['name'] as String,
                      c['students'] as int, c['registered'] as int))
                  .toList()),
      followUp: followUp == null
          ? null
          : FollowUpWork(
              followUp['students'] as int,
              _rows(followUp['items'])
                  .map((c) => ContactStudent(_student(c['student'])!,
                      c['category'] as String, c['description'] as String,
                      urgent: c['severity'] == 'high'))
                  .toList()));
}

LearningWork _learning(WorkJson x) => LearningWork(
    lessons: _rows(x['lessons']).map(_lesson).toList(),
    works: _rows(x['works'])
        .map((w) => WorkToHandIn(
            w['assignment_id'] as String,
            w['offering_id'] as String,
            w['course'] as String,
            w['title'] as String,
            DateTime.parse(w['due_at'] as String)))
        .toList(),
    exams: _rows(x['exams'])
        .map((e) => ExamAhead(e['offering_id'] as String, e['course'] as String,
            e['title'] as String, DateTime.parse(e['starts_at'] as String),
            room: e['room'] as String?))
        .toList(),
    results: _rows(x['results'])
        .map((r) => NewResult(r['offering_id'] as String, r['course'] as String,
            (r['percent'] as num).toDouble()))
        .toList(),
    attention: attentionPointsFrom(x['attention']));

TeachingWork _teaching(WorkJson x) {
  List<T>? lines<T>(String key, T Function(WorkJson) read) =>
      x[key] == null ? null : _rows(x[key]).map(read).toList();
  return TeachingWork(lines('lessons', _lesson)!,
      reports: lines('reports', _lesson),
      copies: lines(
          'copies',
          (c) => CopiesToGrade(c['assignment_id'] as String,
              c['course'] as String, c['title'] as String, c['copies'] as int)),
      marks: lines(
          'marks',
          (m) => MarksToComplete(m['offering_id'] as String,
              m['course'] as String, m['title'] as String, m['missing'] as int)),
      absences: lines(
          'absences',
          (a) => AbsencesToDecide(a['lesson_id'] as String,
              a['course'] as String, a['requests'] as int)));
}

Lesson _lesson(WorkJson x) => Lesson(
    x['id'] as String,
    x['offering_id'] as String,
    x['course'] as String,
    x['title'] as String,
    DateTime.parse(x['starts_at'] as String),
    DateTime.parse(x['ends_at'] as String));

RequestQueue _queue(WorkJson counts, Object? items) => RequestQueue(
    RequestCounts(
        fresh: counts['new'] as int,
        inReview: counts['in_review'] as int,
        waitingStudent: counts['waiting_student'] as int,
        toPrepare: counts['to_prepare'] as int),
    _rows(items)
        .map((r) => DeskRequest(
            id: r['id'] as String,
            kind: r['kind'] as String,
            subject: r['subject'] as String,
            details: r['details'] as String? ?? '',
            note: r['decision_reason'] as String?,
            step: switch (r['state']) {
              'submitted' => RequestStep.fresh,
              'in_review' => RequestStep.inReview,
              'action_required' => RequestStep.waitingStudent,
              _ => RequestStep.toPrepare
            },
            version: r['version'] as int,
            createdAt: r['created_at'] as String,
            student: _student(r['student'])))
        .toList());

WorkStudent? _student(Object? raw) {
  if (raw == null) return null;
  final x = _row(raw);
  return WorkStudent(x['id'] as String, x['name'] as String,
      matricule: x['matricule'] as String?, cohort: x['cohort'] as String?);
}
