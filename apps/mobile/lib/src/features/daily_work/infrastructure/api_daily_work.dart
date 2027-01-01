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
        _ when detail.contains('degree_required') => 'degree_required',
        _ => 'refused',
      });
    }
  }
}

DayOfWork dayOfWorkFrom(WorkJson x) {
  WorkJson? part(String key) => x[key] == null ? null : _row(x[key]);
  final overview = part('overview'),
      courses = part('courses'),
      money = part('money'),
      learning = part('learning'),
      teaching = part('teaching'),
      admissions = part('admissions'),
      requests = part('requests'),
      registrations = part('registrations'),
      followUp = part('follow_up');
  return DayOfWork(
      overview: overview == null ? null : _overview(overview),
      courses: courses == null
          ? null
          : CoursesWork(
              _courseList(courses['without_teacher']),
              _courseList(courses['marks_awaited']),
              _courseList(courses['unwritten_lessons'])),
      juries: x['juries'] == null
          ? null
          : _rows(x['juries'])
              .map((j) => JuryInProgress(j['id'] as String, j['name'] as String,
                  JuryStep.values.byName(j['step'] as String),
                  cohort: j['cohort'] as String?,
                  files: j['files'] as int,
                  filesToVote: j['files_to_vote'] as int,
                  myVotes: j['my_votes_awaited'] as int,
                  filesWaiting: j['files_waiting'] as int? ?? 0))
              .toList(),
      money: money == null ? null : _money(money),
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

Overview _overview(WorkJson x) {
  final students = _row(x['students']),
      admissions = _row(x['admissions']),
      teaching = _row(x['teaching']);
  return Overview(
      students: students['active'] as int,
      registered: students['registered'] as int,
      lastYear: students['last_year'] as int?,
      applications: admissions['received'] as int,
      admitted: admissions['admitted'] as int,
      courses: teaching['courses'] as int,
      teachers: teaching['teachers'] as int,
      money: x['money'] == null
          ? null
          : _rows(x['money'])
              .map((m) => MoneyOverview(
                  m['currency'] as String,
                  m['asked_minor'] as int,
                  m['settled_minor'] as int,
                  m['received_minor'] as int,
                  m['received_before_minor'] as int))
              .toList());
}

CourseList _courseList(Object? raw) {
  final x = _row(raw);
  return CourseList(
      x['count'] as int,
      _rows(x['items'])
          .map((c) => CourseToFollow(
              c['offering_id'] as String, c['course'] as String,
              cohort: c['cohort'] as String?,
              teachers: [...(c['teachers'] as List).cast<String>()],
              days: c['days'] as int? ?? 0,
              lessons: c['lessons'] as int? ?? 0))
          .toList());
}

MoneyWork _money(WorkJson x) {
  final overdue = _row(x['overdue']);
  final drawer = x['drawer'] == null ? null : _row(x['drawer']);
  final drawers = _row(x['drawers'] ?? const {}),
      online = _row(x['online'] ?? const {});
  List<ColleagueDrawer> colleagues(String key) => _rows(drawers[key] ?? const [])
      .map((d) => ColleagueDrawer(d['cashier'] as String,
          d['currency'] as String, DateTime.parse(d['opened_at'] as String),
          closedAt: DateTime.tryParse('${d['closed_at']}'),
          gap: d['variance_minor'] as int? ?? 0,
          note: d['close_note'] as String?))
      .toList();
  return MoneyWork(
      hasDrawer: x.containsKey('drawer'),
      drawer: drawer == null
          ? null
          : OwnDrawer(
              drawer['currency'] as String,
              DateTime.parse(drawer['opened_at'] as String),
              drawer['receipts'] as int,
              drawer['received_minor'] as int),
      openElsewhere: colleagues('open'),
      gaps: colleagues('gaps'),
      lateStudents: overdue['students'] as int,
      lateTotals: _rows(overdue['totals'])
          .map((t) => LateTotal(t['currency'] as String,
              t['overdue_minor'] as int, [...(t['by_age'] as List).cast<int>()]))
          .toList(),
      late: [
        for (final line in _rows(overdue['items']))
          if (_student(line['student']) case final student?)
            LateStudent(student, DateTime.parse(line['oldest_on'] as String), [
              for (final a in _rows(line['amounts']))
                (
                  currency: a['currency'] as String,
                  minor: a['overdue_minor'] as int
                )
            ])
      ],
      withoutFees: x['without_fees'] as int? ?? 0,
      draftSchedules: x['draft_schedules'] as int? ?? 0,
      withoutAnswer: online['without_answer'] as int? ?? 0,
      inDisagreement: online['in_disagreement'] as int? ?? 0);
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
