import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:uuid/uuid.dart';

import '../application/assessment_ports.dart';
import '../application/jury_ports.dart';
import '../domain/jury_models.dart';
import '../domain/assessment_models.dart';
import '../../../core/network/api_client.dart';
import '../../identity/application/identity_repository.dart';
import '../../identity/infrastructure/secure_session_store.dart';
import '../application/teaching_ports.dart';
import '../domain/teaching_models.dart';

typedef _Json = Map<String, dynamic>;
_Json _map(Object? value) => Map<String, dynamic>.from(value as Map);
List<_Json> _rows(Object? value) => (value as List).map(_map).toList();
String _id(String value) {
  if (!RegExp(r'^[a-zA-Z0-9_-]{1,128}$').hasMatch(value)) {
    throw const TeachingFailure('forbidden');
  }
  return Uri.encodeComponent(value);
}

class ApiTeaching
    implements
        TeachingReadPort,
        TeachingCommandPort,
        AttendanceReadPort,
        AttendanceCommandPort,
        AssessmentReadPort,
        AssessmentCommandPort,
        JuryReadPort,
        JuryCommandPort {
  const ApiTeaching(this.api, this.identity);
  final ApiClient api;
  final IdentityRepository identity;

  Future<dynamic> _call(
    String method,
    String path, [
    Object? data,
    bool bytes = false,
  ]) async {
    final revision = SecureSessionStore.sessionRevision;
    try {
      var session = await identity.currentSession();
      if (session == null) throw const TeachingFailure('forbidden');
      final account = session.accountId;
      if (session.accessExpired) session = await identity.refresh();
      if (session.accountId != account ||
          revision != SecureSessionStore.sessionRevision) {
        throw const TeachingFailure('forbidden');
      }
      final response = await api.dio.request<dynamic>(
        path,
        data: data,
        options: Options(
          method: method,
          responseType: bytes ? ResponseType.bytes : ResponseType.json,
          headers: {
            'Authorization': 'Bearer ${session.accessToken}',
            'Cache-Control': 'no-store',
            'Pragma': 'no-cache',
          },
        ),
      );
      if ((await identity.currentSession())?.accountId != account ||
          revision != SecureSessionStore.sessionRevision) {
        throw const TeachingFailure('forbidden');
      }
      return response.data;
    } on DioException catch (e) {
      final status = e.response?.statusCode;
      if (status == null || status >= 500) {
        throw const TeachingFailure('network');
      }
      if (status == 403 || status == 401) {
        throw const TeachingFailure('forbidden');
      }
      if (status == 409) throw const TeachingFailure('conflict');
      throw const TeachingFailure('refused');
    }
  }

  String _base(String i, [String module = 'teaching']) =>
      '/v1/$module/institutions/${_id(i)}';
  String _off(String i, String o, [String module = 'teaching']) =>
      '${_base(i, module)}/offerings/${_id(o)}';
  Future<void> _post(String path, Object body) async {
    await _call('POST', path, body);
  }

  TeachingOffering _offering(_Json x) => TeachingOffering(
        x['id'] as String,
        x['label'] as String,
        x['state'] as String,
        x['row_version'] as int,
      );
  TeachingLesson _lesson(_Json x) => TeachingLesson(
        x['id'] as String,
        x['title'] as String,
        DateTime.parse(x['starts_at'] as String),
        DateTime.parse(x['ends_at'] as String),
        x['state'] as String,
        x['summary'] as String,
        x['row_version'] as int,
      );
  TeachingTopic _topic(_Json x) => TeachingTopic(
        x['id'] as String,
        x['title'] as String,
        x['description'] as String,
        x['state'] as String,
        x['planned_minutes'] as int,
        x['row_version'] as int,
      );
  TeachingSyllabus _syllabus(_Json x) {
    final r = _map(x['syllabus']);
    return TeachingSyllabus(
      r['id'] as String,
      r['title'] as String,
      r['overview'] as String,
      r['state'] as String,
      r['row_version'] as int,
      _rows(x['topics']).map(_topic).toList(),
    );
  }

  List<TeachingChoice> _choices(Object? x, String label, {String id = 'id'}) =>
      _rows(x)
          .map(
            (r) => TeachingChoice(
              r[id] as String,
              (r[label] as String?)?.trim().isNotEmpty == true
                  ? r[label] as String
                  : 'Nom non renseigné',
            ),
          )
          .toList();

  @override
  Future<List<TeachingOffering>> offerings(String i) async =>
      _rows(await _call('GET', '${_base(i)}/me/offerings'))
          .map(_offering)
          .toList();

  @override
  Future<TeachingCatalog> catalog(String i) async {
    final x = await Future.wait([
      _call('GET', '${_base(i)}/courses'),
      _call('GET', '${_base(i, 'campus')}/cohorts'),
      _call('GET', '${_base(i, 'campus')}/periods'),
    ]);
    return TeachingCatalog(
      _rows(x[0])
          .map(
            (r) => TeachingChoice(
              r['id'] as String,
              "${r['code']} — ${r['title']}",
            ),
          )
          .toList(),
      _choices(_rows(x[1]).where((r) => r['active'] == true).toList(), 'name'),
      _choices(_rows(x[2]).where((r) => r['active'] == true).toList(), 'name'),
    );
  }

  @override
  Future<TeachingBoard> board(
    String i,
    String o, {
    required bool administrator,
  }) async {
    final values = await Future.wait([
      _call('GET', _off(i, o)),
      _call('GET', '${_off(i, o)}/syllabi'),
      if (administrator) _allowed('${_off(i, o)}/eligible-teachers'),
    ]);
    final detail = _map(values[0]);
    _Json binding = {};
    if (administrator) {
      try {
        binding = _map(
          await _call('GET', '${_off(i, o, 'academic-delivery')}/curriculum'),
        );
      } on TeachingFailure catch (e) {
        // An offering may still need its published curriculum. No fallback on network/auth failures.
        if (e.code != 'refused' && e.code != 'forbidden') rethrow;
      }
    }
    return TeachingBoard(
      _offering(_map(detail['offering'])),
      _rows(detail['sessions']).map(_lesson).toList(),
      _rows(values[1]).map(_syllabus).toList(),
      _rows(detail['teachers'])
          .where((r) => r['active'] == true)
          .map((r) => r['teacher_account_id'] as String)
          .toSet(),
      binding['bound'] == null
          ? null
          : _map(binding['bound'])['curriculum_course_id'] as String,
      _choices(binding['courses'] ?? [], 'title'),
      administrator
          ? _choices(values[2], 'display_name', id: 'account_id')
          : const [],
    );
  }

  /// Staffing a course and linking it to the programme are two separate rights.
  Future<dynamic> _allowed(String path) async {
    try {
      return await _call('GET', path);
    } on TeachingFailure catch (error) {
      if (error.code != 'forbidden') rethrow;
      return const <dynamic>[];
    }
  }

  @override
  Future<void> createCourse(String i, String code, String title) =>
      _post('${_base(i)}/courses', {'code': code, 'title': title});
  @override
  Future<void> createOffering(
    String i,
    String course,
    String cohort,
    String period,
    String label,
  ) =>
      _post('${_base(i)}/offerings', {
        'course_id': course,
        'cohort_id': cohort,
        'academic_period_id': period,
        'label': label,
      });
  @override
  Future<void> bind(String i, String o, String course) => _post(
        '${_off(i, o, 'academic-delivery')}/curriculum',
        {'curriculum_course_id': course},
      );
  @override
  Future<void> assign(String i, String o, String teacher) => _post(
        '${_off(i, o)}/teachers',
        {'teacher_account_id': teacher, 'role': 'lead'},
      );
  @override
  Future<void> publish(String i, TeachingOffering o) =>
      _post('${_off(i, o.id)}/publish', {'expected_version': o.version});
  @override
  Future<void> plan(
    String i,
    String o,
    String title,
    DateTime starts,
    DateTime ends,
  ) =>
      _post('${_off(i, o)}/sessions', {
        'title': title,
        'starts_at': starts.toUtc().toIso8601String(),
        'ends_at': ends.toUtc().toIso8601String(),
      });
  @override
  Future<void> complete(String i, TeachingLesson lesson, String summary) =>
      _post('${_base(i)}/sessions/${_id(lesson.id)}/complete', {
        'summary': summary,
        'expected_version': lesson.version,
      });
  @override
  Future<void> cancel(String i, TeachingLesson lesson) => _post(
        '${_base(i)}/sessions/${_id(lesson.id)}/cancel',
        {'expected_version': lesson.version},
      );
  @override
  Future<void> createSyllabus(
    String i,
    String o,
    String title,
    String overview,
  ) =>
      _post('${_off(i, o)}/syllabi', {'title': title, 'overview': overview});
  @override
  Future<void> addTopic(
    String i,
    TeachingSyllabus s,
    String title,
    String description,
    int minutes,
  ) =>
      _post('${_base(i)}/syllabi/${_id(s.id)}/topics', {
        'title': title,
        'description': description,
        'planned_minutes': minutes,
      });
  @override
  Future<void> approve(String i, TeachingSyllabus s) => _post(
        '${_base(i)}/syllabi/${_id(s.id)}/approve',
        {'expected_version': s.version},
      );
  @override
  Future<void> progress(String i, TeachingTopic topic, String state) => _post(
        '${_base(i)}/topics/${_id(topic.id)}/progress',
        {'state': state, 'expected_version': topic.version},
      );

  String _att(String i) => _base(i, 'campus-operations');
  String _grade(String i) => _base(i, 'gradebook');
  RosterStudent _student(_Json x) => RosterStudent(
        x['account_id'] as String,
        x['display_name'] as String? ?? 'Nom non renseigné',
        x['matricule'] as String? ?? '',
      );
  AttendanceRecordView? _record(dynamic raw) {
    if (raw == null) return null;
    final x = _map(raw);
    return AttendanceRecordView(
      x['status'] as String,
      x['review'] as String,
      x['row_version'] as int,
    );
  }

  @override
  Future<AttendanceBoard> attendance(String i, String lesson) async {
    final x = _map(
      await _call(
        'GET',
        '${_att(i)}/teaching-sessions/${_id(lesson)}/attendance',
      ),
    );
    final s = x['session'] == null ? null : _map(x['session']);
    return AttendanceBoard(
      s == null
          ? null
          : AttendanceSessionView(
              s['id'] as String,
              s['state'] as String,
              s['row_version'] as int,
              DateTime.parse(s['opens_at'] as String),
              DateTime.parse(s['closes_at'] as String),
            ),
      _rows(x['roster'])
          .map((r) => AttendanceRow(_student(r), _record(r['record'])))
          .toList(),
      _record(x['record']),
      _rows(x['absences'])
          .map(
            (a) => AbsenceView(
              a['id'] as String,
              a['student_account_id'] as String,
              a['reason'] as String,
              a['state'] as String,
              a['decision_reason'] as String? ?? '',
              a['row_version'] as int,
            ),
          )
          .toList(),
    );
  }

  @override
  Future<String> code(String i, String session) async => _map(
        await _call('GET', '${_att(i)}/attendance/${_id(session)}/qr'),
      )['token'] as String;
  @override
  Future<void> createAttendance(String i, String lesson) =>
      _post('${_att(i)}/attendance', {'teaching_session_id': lesson});
  @override
  Future<void> transitionAttendance(
    String i,
    AttendanceSessionView s,
    bool open,
  ) =>
      _post('${_att(i)}/attendance/${_id(s.id)}/${open ? 'open' : 'close'}', {
        'expected_version': s.version,
      });
  static Future<String>? _deviceIdFuture;
  Future<String> _deviceId() async {
    final existing = _deviceIdFuture;
    if (existing != null) return existing;
    final work = () async {
      const store = FlutterSecureStorage();
      const key = 'attendance.installationId';
      final stored = await store.read(key: key);
      if (stored != null && stored.isNotEmpty) return stored;
      final created = 'attendance-${const Uuid().v4()}';
      await store.write(key: key, value: created);
      return created;
    }();
    _deviceIdFuture = work;
    try {
      return await work;
    } finally {
      _deviceIdFuture = null;
    }
  }

  @override
  Future<void> bindInstallation(String i) async => _post(
        '${_att(i)}/attendance/devices/bind',
        {'device_id': await _deviceId()},
      );
  @override
  Future<void> scanAttendance(String i, String session, String token) async =>
      _post('${_att(i)}/attendance/${_id(session)}/scan', {
        'token': token,
        'device_id': await _deviceId(),
      });
  @override
  Future<void> reviewAttendance(
    String i,
    String session,
    AttendanceRow row,
    String status,
    String decision,
    String reason,
  ) =>
      _post('${_att(i)}/attendance/${_id(session)}/review', {
        'student_account_id': row.student.id,
        'status': status,
        'decision': decision,
        'reason': reason,
        'expected_version': row.record!.version,
      });
  @override
  Future<void> submitAbsence(String i, String session, String reason) => _post(
        '${_att(i)}/absence-requests',
        {'attendance_session_id': session, 'reason': reason},
      );
  @override
  Future<void> decideAbsence(
    String i,
    AbsenceView a,
    String decision,
    String reason,
  ) =>
      _post('${_att(i)}/absence-requests/${_id(a.id)}/decision', {
        'decision': decision,
        'reason': reason,
        'expected_version': a.version,
      });
  ExamView _exam(_Json s, String title) => ExamView(
        s['id'] as String,
        s['component_id'] as String,
        title,
        s['kind'] as String,
        s['state'] as String,
        DateTime.parse(s['starts_at'] as String),
        DateTime.parse(s['ends_at'] as String),
        s['room'] as String? ?? '',
        s['instructions'] as String? ?? '',
        s['row_version'] as int,
      );
  @override
  Future<GradebookBoard> gradebook(
    String i,
    String o, {
    required bool student,
  }) async {
    if (student) {
      final x = _map(
        await _call('GET', '${_off(i, o, 'gradebook')}/my-assessment'),
      );
      final r = x['result'] == null ? null : _map(x['result']);
      return GradebookBoard(
        null,
        [],
        [],
        [],
        _rows(x['sessions'])
            .map((s) => _exam(_map(s['session']), s['title'] as String))
            .toList(),
        result: r == null
            ? null
            : ResultView(
                (r['percent'] as num).toDouble(),
                r['passed'] as bool,
                r['complete'] as bool,
                (r['components'] as List).cast<String>(),
              ),
      );
    }
    final x = _map(await _call('GET', '${_off(i, o, 'gradebook')}/gradebook'));
    final g = x['gradebook'] == null ? null : _map(x['gradebook']);
    final components = _rows(x['components'])
        .map(
          (c) => GradeComponentView(
            c['id'] as String,
            c['title'] as String,
            c['kind'] as String,
            (c['weight_percent'] as num).toDouble(),
            (c['max_score'] as num).toDouble(),
            c['source_assignment_id'] as String?,
          ),
        )
        .toList();
    final titles = {for (final c in components) c.id: c.title};
    return GradebookBoard(
      g == null
          ? null
          : GradebookView(
              g['id'] as String,
              g['title'] as String,
              g['state'] as String,
              (g['pass_percent'] as num).toDouble(),
              g['row_version'] as int,
            ),
      _rows(x['students']).map(_student).toList(),
      components,
      _rows(x['marks'])
          .map(
            (m) => MarkView(
              m['component_id'] as String,
              m['student_account_id'] as String,
              (m['score'] as num?)?.toDouble(),
              m['state'] as String,
              m['attendance'] as String,
              m['note'] as String? ?? '',
              m['row_version'] as int,
            ),
          )
          .toList(),
      _rows(x['sessions'])
          .map((s) => _exam(s, titles[s['component_id']] ?? 'Évaluation'))
          .toList(),
    );
  }

  @override
  Future<List<TeachingChoice>> assignments(String i, String o) async =>
      _choices(
        _rows(await _call('GET', '${_off(i, o, 'assignments')}/assignments'))
            .map((r) => _map(r['assignment']))
            .toList(),
        'title',
      );
  @override
  Future<void> createBook(
    String i,
    String o,
    String title,
    double passPercent,
  ) =>
      _post('${_off(i, o, 'gradebook')}/gradebooks', {
        'title': title,
        'pass_percent': passPercent,
      });
  @override
  Future<void> addComponent(
    String i,
    String book,
    String title,
    String kind,
    double weight,
    double maxScore,
    String? assignment,
  ) =>
      _post('${_grade(i)}/gradebooks/${_id(book)}/components', {
        'title': title,
        'kind': kind,
        'weight_percent': weight,
        'max_score': maxScore,
        'source_assignment_id': assignment,
      });
  @override
  Future<void> transitionBook(
    String i,
    GradebookView book,
    String action, {
    String? reason,
  }) =>
      _post('${_grade(i)}/gradebooks/${_id(book.id)}/${_id(action)}', {
        'expected_version': book.version,
        if (reason != null) 'reason': reason,
      });
  @override
  Future<void> mark(
    String i,
    String book,
    GradeComponentView c,
    RosterStudent student,
    MarkView? previous,
    double? score,
    String attendance,
    String note,
    bool validated,
  ) async {
    await _call(
      'PUT',
      '${_grade(i)}/gradebooks/${_id(book)}/components/${_id(c.id)}/mark',
      {
        'student_account_id': student.id,
        'score': score,
        'attendance': attendance,
        'note': note,
        'validated': validated,
        'expected_version': previous?.version,
      },
    );
  }

  @override
  Future<void> importAssignment(
    String i,
    String book,
    String component,
  ) =>
      _post(
        '${_grade(i)}/gradebooks/${_id(book)}/components/${_id(component)}/import-assignment-results',
        {},
      );
  @override
  Future<void> scheduleExam(
    String i,
    String book,
    String c,
    String kind,
    DateTime starts,
    DateTime ends,
    String room,
    String instructions,
  ) =>
      _post(
        '${_grade(i)}/gradebooks/${_id(book)}/components/${_id(c)}/exam-sessions',
        {
          'kind': kind,
          'starts_at': starts.toUtc().toIso8601String(),
          'ends_at': ends.toUtc().toIso8601String(),
          'room': room,
          'instructions': instructions,
        },
      );
  @override
  Future<void> transitionExam(
    String i,
    ExamView e,
    String target,
    String reason,
  ) =>
      _post('${_grade(i)}/exam-sessions/${_id(e.id)}/transition', {
        'expected_version': e.version,
        'target': target,
        'reason': reason,
      });

  String _jury(String i) => '/v1/jury/institutions/${_id(i)}';
  JurySessionView _jurySession(_Json s) => JurySessionView(
        s['id'] as String,
        s['name'] as String,
        s['state'] as String,
        (s['min_credits'] as num).toDouble(),
        s['quorum'] as int,
        s['row_version'] as int,
        lmd: s['rules'] != null,
        postponedBecause: s['deferral_reason'] as String?,
        place: [s['cohort_name'], s['year_name']]
            .whereType<String>()
            .where((x) => x.isNotEmpty)
            .join(' • '),
      );
  JuryOutcomeView _juryOutcome(_Json o) => JuryOutcomeView(
        o['decision'] as String,
        (o['credits_earned'] as num).toDouble(),
        (o['credits_required'] as num).toDouble(),
        o['reason'] as String,
        average: (o['average'] as num?)?.toDouble(),
        honour: o['honour'] as String?,
      );
  @override
  Future<JuryHomeView> juryHome(String i, {required bool student}) async {
    if (student) {
      final d = _rows(await _call('GET', '${_jury(i)}/my-decisions'));
      return JuryHomeView(
        [],
        [],
        d
            .map(
              (x) => JuryDecisionView(
                _jurySession(_map(x['session'])),
                _juryOutcome(_map(x['outcome'])),
              ),
            )
            .toList(),
      );
    }
    final values = await Future.wait([
      _call('GET', '${_jury(i)}/sessions'),
      _call('GET', '${_jury(i)}/options'),
    ]);
    return JuryHomeView(
      _rows(values[0]).map(_jurySession).toList(),
      _rows(values[1])
          .map(
            (o) => JuryOption(
              o['cohort_id'] as String,
              o['academic_year_id'] as String,
              o['curriculum_id'] as String,
              o['cohort_name'] as String,
              o['year_name'] as String,
              o['curriculum_name'] as String,
              afterResits: o['after_resits'] == true,
            ),
          )
          .toList(),
      [],
    );
  }

  @override
  Future<JuryBoard> juryBoard(String i, String session) async {
    final d = _map(
      await _call('GET', '${_jury(i)}/sessions/${_id(session)}/board'),
    );
    final minutes = d['minutes'] == null ? null : _map(d['minutes']);
    return JuryBoard(
      _jurySession(_map(d['session'])),
      _rows(d['students'])
          .map(
            (s) => JuryStudentView(
              s['student_id'] as String,
              s['name'] as String,
              s['matricule'] as String,
              s['outcome'] == null ? null : _juryOutcome(_map(s['outcome'])),
              _rows(s['votes'])
                  .map(
                    (v) => JuryVoteView(
                      v['account_id'] as String,
                      v['choice'] as String,
                      v['rationale'] as String,
                    ),
                  )
                  .toList(),
              missing: [...?(s['missing'] as List?)?.cast<String>()],
              again: [...?(s['again'] as List?)?.cast<String>()],
            ),
          )
          .toList(),
      _rows(d['members']).map((m) {
        final v = _map(m['member']);
        return JuryMemberView(
          v['account_id'] as String,
          m['name'] as String,
          v['role'] as String,
          v['voting'] as bool,
          m['active'] as bool,
        );
      }).toList(),
      _rows(d['eligible_members'])
          .map(
            (m) => JuryMemberView(
              m['account_id'] as String,
              m['name'] as String,
              'member',
              true,
              true,
            ),
          )
          .toList(),
      minutes == null
          ? null
          : JuryMinutesView(
              minutes['content_hash'] as String,
              minutes['outcome_count'] as int,
            ),
      waiting: d['waiting'] as int? ?? 0,
      resitsReady: d['resits_ready'] == true,
    );
  }

  @override
  Future<void> createJury(
    String i,
    JuryOption o,
    String name,
    double credits,
    int quorum,
    JuryRules rules,
  ) =>
      _post('${_jury(i)}/sessions', {
        'cohort_id': o.cohort,
        'academic_year_id': o.year,
        'curriculum_id': o.curriculum,
        'name': name,
        'min_credits': credits,
        'quorum': quorum,
        'rules': {
          'semesters': rules.semesters,
          'compensate_in_unit': rules.inUnit,
          'compensate_in_semester': rules.inSemester,
          'eliminatory_mark': rules.eliminatory,
          'honours': rules.honours,
          'debt_credits': rules.debt,
        },
      });
  @override
  Future<void> evaluateWholeJury(String i, String s, String reason) =>
      _post('${_jury(i)}/sessions/${_id(s)}/evaluate-all', {'reason': reason});
  @override
  Future<void> adoptWholeJury(String i, String s, String reason) =>
      _post('${_jury(i)}/sessions/${_id(s)}/adopt-all', {'reason': reason});
  @override
  Future<Uint8List> juryDocument(String i, String s, String kind) async =>
      Uint8List.fromList(
        (await _call(
          'GET',
          '${_jury(i)}/sessions/${_id(s)}/documents/${_id(kind)}.pdf',
          null,
          true,
        )) as List<int>,
      );
  @override
  Future<JuryGrid> juryGrid(String i, String s) async {
    final d = _map(await _call('GET', '${_jury(i)}/sessions/${_id(s)}/grid'));
    return JuryGrid(
      _jurySession(_map(d['session'])),
      _rows(d['students']).map((row) {
        final t = _map(row['transcript']);
        return JuryGridRow(
          rank: row['rank'] as int?,
          name: row['name'] as String,
          matricule: row['matricule'] as String,
          average: (t['average'] as num?)?.toDouble(),
          earned: (t['earned'] as num).toDouble(),
          credits: (t['credits'] as num).toDouble(),
          decision: t['decision'] as String,
          honour: t['honour'] as String?,
          units: [
            for (final semester in _rows(t['semesters']))
              for (final unit in _rows(semester['units']))
                JuryUnitView(
                  unit['code'] as String,
                  (unit['average'] as num?)?.toDouble(),
                  unit['outcome'] as String,
                  [
                    for (final c in _rows(unit['courses']))
                      (c['title'] as String, (c['mark'] as num?)?.toDouble()),
                  ],
                ),
          ],
        );
      }).toList(),
    );
  }

  @override
  Future<void> appointJuryMember(
    String i,
    String s,
    String account,
    String role,
    bool voting,
  ) =>
      _post('${_jury(i)}/sessions/${_id(s)}/members', {
        'account_id': account,
        'role': role,
        'voting': voting,
      });
  @override
  Future<void> evaluateJuryStudent(
    String i,
    String s,
    String student,
    String reason,
  ) =>
      _post('${_jury(i)}/sessions/${_id(s)}/evaluate', {
        'student_id': student,
        'reason': reason,
      });
  @override
  Future<void> voteJury(
    String i,
    String s,
    String student,
    String choice,
    String rationale,
  ) =>
      _post('${_jury(i)}/sessions/${_id(s)}/votes', {
        'student_id': student,
        'choice': choice,
        'rationale': rationale,
      });
  @override
  Future<void> transitionJury(String i, JurySessionView s, String action,
          {String? postponedBecause}) =>
      _post('${_jury(i)}/sessions/${_id(s.id)}/${_id(action)}', {
        if (postponedBecause != null) 'deferral_reason': postponedBecause,
        'expected_version': s.version,
      });
  @override
  Future<void> generateJuryMinutes(String i, String s) =>
      _post('${_jury(i)}/sessions/${_id(s)}/minutes', {});
}
