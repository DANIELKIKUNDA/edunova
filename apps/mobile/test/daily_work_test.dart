import 'package:edunova/src/core/di/providers.dart';
import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/presentation/campus_workspace_providers.dart';
import 'package:edunova/src/features/daily_work/application/daily_work_ports.dart';
import 'package:edunova/src/features/daily_work/domain/daily_work.dart';
import 'package:edunova/src/features/daily_work/infrastructure/api_daily_work.dart';
import 'package:edunova/src/features/daily_work/presentation/daily_work_labels.dart';
import 'package:edunova/src/features/daily_work/presentation/faculty_work.dart';
import 'package:edunova/src/features/daily_work/presentation/help_desk_page.dart';
import 'package:edunova/src/features/daily_work/presentation/leadership_work.dart';
import 'package:edunova/src/features/daily_work/presentation/learning_work.dart';
import 'package:edunova/src/features/daily_work/presentation/money_work.dart';
import 'package:edunova/src/features/daily_work/presentation/teaching_work.dart';
import 'package:edunova/src/features/daily_work/presentation/today_panel.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

CampusWorkspace _workspace(Set<String>? permissions,
        [CampusWorkspaceRole role = CampusWorkspaceRole.registrar]) =>
    CampusWorkspace(
    institutionId: 'i',
    institutionName: 'Institut fictif',
    accountId: 'a',
    role: role,
    unitId: null,
    verifiedAt: DateTime(2027),
    permissions: permissions);

class _Workspace implements CampusWorkspaceReadPort {
  _Workspace(this.permissions);
  final Set<String> permissions;
  @override
  Future<CampusWorkspace> load(String id) async => _workspace(permissions);
}

const _aline = {'id': 's', 'name': 'Aline Fictive', 'matricule': 'M-1', 'cohort': 'Bac 1'};
Map<String, dynamic> _request(String id, String kind, String state) => {
      'id': id, 'kind': kind, 'subject': 'Sujet $id', 'details': '', 'state': state,
      'decision_reason': null, 'version': 2, 'created_at': '2026-12-30T08:00:00Z', 'student': _aline
    };
Map<String, dynamic> _day() => {
      'date': '2026-12-31',
      'admissions': {'to_check': 14, 'to_decide': 2, 'oldest_days': 5},
      'requests': {
        'new': 1, 'in_review': 0, 'waiting_student': 0, 'to_prepare': 1,
        'items': [_request('r', 'appeal', 'submitted')]
      },
      'registrations': {
        'missing': 19,
        'cohorts': [
          {'name': 'BAC2 Médecine', 'students': 95, 'registered': 76}
        ]
      },
      'follow_up': {
        'students': 1,
        'items': [
          {'student': _aline, 'category': 'attendance', 'severity': 'high', 'description': 'Quatre absences'}
        ]
      }
    };

class _Work implements DailyWorkReadPort, HelpDeskCommandPort {
  bool down = false;
  Map<String, dynamic>? overview;
  final done = <String>[];
  @override
  Future<DayOfWork> today(String institution) async =>
      down
          ? throw StateError('offline')
          : dayOfWorkFrom({..._day(), if (overview != null) 'overview': overview});
  @override
  Future<RequestQueue> requests(String institution) async => dayOfWorkFrom({
        'requests': {
          'new': 1, 'in_review': 0, 'waiting_student': 0, 'to_prepare': 2,
          'items': [
            _request('new', 'appeal', 'submitted'),
            _request('fix', 'admin_correction', 'approved'),
            _request('doc', 'attestation', 'approved'),
          ]
        }
      }).requests!;
  @override
  Future<void> move(String institution, DeskRequest request, String state,
          String note) async =>
      done.add('${request.id} $state');
  @override
  Future<void> answer(
          String institution, DeskRequest request, String note) async =>
      done.add('${request.id} $note');
  @override
  Future<void> issueDocument(
          String institution, DeskRequest request, String title) async =>
      done.add('${request.id} document $title');
}

Future<void> _open(WidgetTester tester, _Work work, Widget page,
    [Set<String> permissions = const {}]) async {
  tester.view.physicalSize = const Size(412, 2400);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(ProviderScope(overrides: [
    authSessionProvider.overrideWith((ref) async => null),
    campusWorkspaceQueryProvider
        .overrideWithValue(LoadCampusWorkspace(_Workspace(permissions))),
    dailyWorkReadProvider.overrideWithValue(work),
    helpDeskCommandProvider.overrideWithValue(work),
  ], child: MaterialApp(home: page)));
  await tester.pumpAndSettle();
}

Widget _panel(Set<String> permissions) => Scaffold(
    body: SingleChildScrollView(
        child: TodayPanel(workspace: _workspace(permissions))));

Map<String, dynamic> _lesson(String id, String title, String day) => {
      'id': id, 'offering_id': 'o', 'course': 'Histologie', 'title': title,
      'starts_at': '${day}T10:00:00', 'ends_at': '${day}T12:00:00'
    };

void main() {
  test('days are named the way people say them', () {
    final now = DateTime(2026, 12, 31, 23);
    expect(dayLabel(DateTime(2026, 12, 31, 8), now), 'Aujourd’hui');
    expect(dayLabel(DateTime(2027, 1, 1, 0, 30), now), 'Demain');
    expect(dayLabel(DateTime(2026, 12, 28), now), 'Lundi 28/12');
  });

  test('a newcomer without classes nor students has an empty day', () {
    final day = dayOfWorkFrom({
      'follow_up': {'students': 0, 'items': <Object>[]}
    });
    expect(day.isEmpty, isTrue);
  });

  test('what has waited says since when', () {
    final now = DateTime.utc(2027, 1, 1, 9);
    expect(waitingLabel('2026-12-30T08:00:00Z', now), ' · depuis 2 jours');
    expect(waitingLabel('2026-12-31T08:00:00Z', now), ' · depuis 1 jour');
    expect(waitingLabel('2027-01-01T08:00:00Z', now), '');
  });

  test('each thing to do leads to the page where it is done', () {
    final work = dayOfWorkFrom({
      'teaching': {
        'lessons': [_lesson('l', 'Épithéliums', '2027-01-01')],
        'reports': [_lesson('r', 'Introduction', '2026-12-28')],
        'copies': [
          {'assignment_id': 'tp', 'course': 'Histologie', 'title': 'TP 1', 'copies': 12}
        ],
        'marks': [
          {'offering_id': 'o', 'course': 'Histologie', 'title': 'Interrogation', 'missing': 1}
        ],
      }
    }).teaching!;
    final lines = TeachingWorkLines(work, 'i', DateTime(2026, 12, 31, 9));
    expect(work.absences, isNull);
    expect(lines.lessons.single.subtitle,
        'Demain, 10:00 – 12:00 · Épithéliums');
    expect([for (final l in lines.toDo) (l.title, l.path)], [
      ('12 copies à corriger', '/campus/tp/i/tp'),
      ('1 cote manquante', '/campus/pedagogy/i/o/assessments'),
      ('Cahier de cours à remplir', '/campus/pedagogy/i/o'),
    ]);
  });

  test('the day concerns whoever has something to treat', () {
    expect(TodayPanel.concerns(_workspace({'requests.view'})), isTrue);
    expect(TodayPanel.concerns(_workspace({'finance.view'})), isTrue);
    expect(TodayPanel.concerns(_workspace({'rooms.manage'})), isFalse);
    expect(TodayPanel.concerns(_workspace(null)), isFalse);
  });

  test('the student sees what to settle, hand in, prepare and read', () {
    final lines = LearningWorkLines(
        dayOfWorkFrom({
          'learning': {
            'lessons': [_lesson('l', 'Épithéliums', '2027-01-01')],
            'works': [
              {'assignment_id': 'a', 'offering_id': 'o', 'course': 'Histologie', 'title': 'TP 1', 'due_at': '2026-12-30T08:00:00'},
              {'assignment_id': 'b', 'offering_id': 'o', 'course': 'Histologie', 'title': 'TP 2', 'due_at': '2027-01-01T18:00:00'}
            ],
            'exams': [
              {'offering_id': 'o', 'course': 'Histologie', 'title': 'Examen', 'starts_at': '2027-01-04T08:00:00', 'room': 'Salle A'}
            ],
            'results': [
              {'offering_id': 'o', 'course': 'Anatomie', 'percent': 72.5}
            ],
            'attention': [
              {'code': 'payment_due', 'blocking': false, 'due_on': '2027-01-15', 'blocks': <String>[]}
            ]
          }
        }).learning!,
        'i',
        DateTime(2026, 12, 31, 9));
    expect(lines.attention.single.title, 'Solde à payer avant le 15/01/2027');
    expect([for (final l in lines.works) l.subtitle], [
      'Histologie · en retard, encore accepté',
      'Histologie · pour demain à 18:00'
    ]);
    expect(lines.works.first.path, '/campus/tp/i/a?offering=o');
    expect(lines.exams.single.subtitle, 'Lundi 04/01 à 08:00 · Salle A');
    expect(lines.results.single.subtitle, '14,5 / 20');
  });

  test('the cash office sees its drawer, what looks wrong and who is late', () {
    MoneyWorkLines lines(Map<String, dynamic> money) => MoneyWorkLines(
        dayOfWorkFrom({'money': money}).money!, 'i', DateTime(2026, 12, 31, 9));
    final nothing = {'students': 0, 'totals': [], 'items': []};
    expect(lines({'overdue': nothing}).drawer, isEmpty);
    expect(lines({'overdue': nothing, 'drawer': null}).drawer.single.title,
        'Votre caisse est fermée');
    final day = lines({
      'drawer': {'currency': 'CDF', 'opened_at': '2026-12-28T08:05:00', 'receipts': 3, 'received_minor': 125000},
      'drawers': {
        'open': [
          {'cashier': 'Paul', 'currency': 'CDF', 'opened_at': '2026-12-31T08:00:00'},
          {'cashier': 'Rose', 'currency': 'CDF', 'opened_at': '2026-12-28T08:00:00'}
        ],
        'gaps': [
          {'cashier': 'Jean', 'currency': 'CDF', 'opened_at': '2026-12-28T08:00:00', 'closed_at': '2026-12-28T17:00:00', 'variance_minor': -1000, 'close_note': 'Billet manquant'}
        ]
      },
      'without_fees': 2,
      'online': {'without_answer': 1, 'in_disagreement': 0},
      'overdue': {
        'students': 9,
        'totals': [
          {'currency': 'USD', 'overdue_minor': 3000, 'by_age': [1000, 0, 0, 2000]}
        ],
        'items': [
          {'student_id': 's', 'oldest_on': '2026-09-15', 'student': _aline, 'amounts': [{'currency': 'USD', 'overdue_minor': 3000}]}
        ]
      }
    });
    expect(day.drawer.single.title,
        'Votre caisse est restée ouverte : clôturez-la');
    expect([for (final l in day.toCheck) l.title], [
      'Manquant de 10,00 CDF',
      'Caisse jamais clôturée',
      '1 paiement mobile sans réponse',
      '2 étudiants inscrits sans frais'
    ]);
    expect(day.totals.single.detail,
        '30 jours ou moins : 10,00 USD\nplus de 90 jours : 20,00 USD');
    expect(day.late.single.subtitle, '30,00 USD · depuis le 15/09/2026');
    expect(day.late.single.path,
        '/campus/finance/i?section=recouvrement&student=s');
  });

  test('the dean sees the juries and the courses to chase', () {
    Map<String, dynamic> course(Map<String, dynamic> more) => {
          'count': 1,
          'items': [
            {'offering_id': 'o', 'course': 'Histologie', 'cohort': 'Bac 1', 'teachers': ['Mme Rose'], ...more}
          ]
        };
    Map<String, dynamic> jury(String step, int mine) => {
          'id': 'j', 'name': 'Session 1', 'cohort': 'Bac 1', 'step': step,
          'files': 4, 'files_to_vote': 4, 'my_votes_awaited': mine
        };
    final day = FacultyWorkLines(
        dayOfWorkFrom({
          'courses': {
            'without_teacher': {'count': 0, 'items': <Object>[]},
            'marks_awaited': course({'days': 3}),
            'unwritten_lessons': course({'lessons': 1}),
          },
          'juries': [jury('vote', 4), jury('minutes', 0)]
        }),
        'i');
    expect([for (final l in day.juries) l.title],
        ['4 dossiers attendent votre vote', 'Procès-verbal à rédiger']);
    expect([for (final g in day.courses) g.title],
        ['Cotes attendues', 'Cahiers de cours en retard']);
    expect(day.courses.first.lines.single.subtitle,
        'examen terminé depuis 3 jours · Mme Rose');
    expect(day.courses.last.lines.single.subtitle,
        '1 séance non remplie · Mme Rose');
  });

  const figures = {
    'students': {'active': 120, 'registered': 101, 'last_year': 90},
    'admissions': {'received': 1, 'admitted': 0},
    'teaching': {'courses': 12, 'teachers': 8},
    'money': [
      {'currency': 'CDF', 'asked_minor': 100000, 'settled_minor': 25000, 'received_minor': 25000, 'received_before_minor': 0}
    ]
  };

  test('the institution at a glance', () {
    final view = LeadershipWorkLines(
        dayOfWorkFrom({..._day(), 'overview': figures}), 'i');
    expect([for (final f in view.figures) '${f.value} ${f.label}'], [
      '101 étudiants inscrits',
      '1 candidature reçue',
      '12 cours donnés',
      '250,00 CDF reçus en 30 jours'
    ]);
    expect(view.figures.first.detail,
        'sur 120 dossiers actifs · 90 l’année passée');
    expect(view.figures.last.detail,
        '0,00 CDF les 30 jours d’avant · 25 % des frais de l’année réglés');
    expect([for (final l in view.stuck) l.title], [
      '14 candidatures à vérifier',
      '2 admissions à décider',
      '2 demandes au guichet',
      '19 inscriptions à terminer'
    ]);
  });

  testWidgets('the rector starts from the figures, the office from its work',
      (tester) async {
    final work = _Work()..overview = figures;
    Widget panel(CampusWorkspaceRole role) => Scaffold(
        key: ValueKey(role),
        body: SingleChildScrollView(
            child: TodayPanel(
                workspace: _workspace({'analytics.reports'}, role))));
    await _open(tester, work, panel(CampusWorkspaceRole.rector));
    expect(find.text('Ce qui bloque'), findsOneWidget);
    expect(find.text('Inscriptions par promotion'), findsNothing);
    await tester.tap(find.text('Détail du travail'));
    await tester.pumpAndSettle();
    expect(find.text('Inscriptions par promotion'), findsOneWidget);
    await _open(tester, work, panel(CampusWorkspaceRole.academicAdmin));
    expect(find.text('Inscriptions par promotion'), findsOneWidget);
  });

  testWidgets('the day says what waits', (tester) async {
    await _open(tester, _Work(), _panel({'requests.view'}));
    expect(find.text('candidatures à vérifier'), findsOneWidget);
    expect(find.text('la plus ancienne attend depuis 5 j, 2 à décider'),
        findsOneWidget);
    expect(find.text('surtout en BAC2 Médecine'), findsOneWidget);
    expect(find.text('76 sur 95'), findsOneWidget);
    expect(find.textContaining('Recours · Nouvelle'), findsOneWidget);
    expect(find.text('Présences : Quatre absences'), findsOneWidget);
  });

  testWidgets('a failure is told and can be retried', (tester) async {
    final work = _Work()..down = true;
    await _open(tester, work, _panel({'requests.view'}));
    expect(find.textContaining('n’a pas pu être chargé'), findsOneWidget);
    work.down = false;
    await tester.tap(find.text('Recharger'));
    await tester.pumpAndSettle();
    expect(find.text('76 sur 95'), findsOneWidget);
  });

  testWidgets('a request goes to its end', (tester) async {
    final work = _Work();
    await _open(tester, work, const HelpDeskPage(id: 'i'),
        {'requests.view', 'requests.decide', 'requests.fulfil', 'documents.issue'});
    await tester.tap(find.text('Prendre en charge'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Répondre et terminer'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'Nom corrigé');
    await tester.tap(find.text('Valider'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Délivrer le document'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Valider'));
    await tester.pumpAndSettle();
    expect(work.done,
        ['new in_review', 'fix Nom corrigé', 'doc document Attestation']);
  });

  testWidgets('whoever may only look has no button', (tester) async {
    await _open(
        tester, _Work(), const HelpDeskPage(id: 'i'), {'requests.view'});
    expect(find.text('Aline Fictive'), findsNWidgets(3));
    expect(find.text('Prendre en charge'), findsNothing);
    await _open(tester, _Work(), const HelpDeskPage(id: 'i', key: Key('x')),
        {'student.open'});
    expect(find.textContaining('Accès refusé'), findsOneWidget);
  });
}
