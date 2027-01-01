import 'package:edunova/src/features/campus/application/load_campus_workspace.dart';
import 'package:edunova/src/features/campus/domain/campus_workspace.dart';
import 'package:edunova/src/features/campus/presentation/campus_workspace_providers.dart';
import 'package:edunova/src/features/university_pedagogy/application/jury_ports.dart';
import 'package:edunova/src/features/university_pedagogy/domain/jury_models.dart';
import 'package:edunova/src/features/university_pedagogy/presentation/jury_page.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class Workspace implements CampusWorkspaceReadPort {
  CampusWorkspaceRole role = CampusWorkspaceRole.owner;
  @override
  Future<CampusWorkspace> load(String i) async => CampusWorkspace(
      institutionId: i,
      institutionName: 'Institut test',
      accountId: 'o',
      role: role,
      unitId: null,
      verifiedAt: DateTime(2026));
}

class Gateway implements JuryReadPort, JuryCommandPort {
  String state = 'draft';
  int writes = 0, reads = 0;
  String? because;
  List<JuryStudentView> late = const [];
  @override
  Future<JuryHomeView> juryHome(String i, {required bool student}) async {
    reads++;
    return JuryHomeView(
        [],
        [],
        student && state == 'published'
            ? [
                const JuryDecisionView(
                    JurySessionView('s', 'Session', 'published', 3, 1, 3),
                    JuryOutcomeView('pass', 3, 3, 'Motif'))
              ]
            : []);
  }

  @override
  Future<JuryBoard> juryBoard(String i, String s) async {
    reads++;
    return JuryBoard(
        JurySessionView(s, 'Session', state, 3, 1, writes + 1),
        [
          const JuryStudentView(
              'st',
              'Alice privée',
              'M001',
              JuryOutcomeView('pass', 3, 3, 'Motif'),
              [JuryVoteView('o', 'approve', 'Conforme')]),
          ...late
        ],
        const [JuryMemberView('o', 'Responsable', 'president', true, true)],
        [],
        null,
        waiting: late.length);
  }

  @override
  Future<JuryGrid> juryGrid(String i, String s) async =>
      JuryGrid(JurySessionView(s, 'Session', state, 3, 1, 1, lmd: true), const [
        JuryGridRow(
            rank: 1,
            name: 'Alice privée',
            matricule: 'M001',
            average: 12.5,
            earned: 30,
            credits: 30,
            decision: 'pass',
            honour: 'Satisfaction',
            units: [
              JuryUnitView('MOR1', 11, 'compensated', [('Histologie', 9)])
            ])
      ]);

  @override
  Future<void> transitionJury(
      String i, JurySessionView s, String action,
      {String? postponedBecause}) async {
    writes++;
    because = postponedBecause;
    state = 'locked';
  }

  @override
  dynamic noSuchMethod(Invocation x) => super.noSuchMethod(x);
}

Widget app(Workspace w, Gateway g, Widget body) => ProviderScope(overrides: [
      campusWorkspaceQueryProvider.overrideWithValue(LoadCampusWorkspace(w)),
      juryReadProvider.overrideWithValue(g),
      juryCommandProvider.overrideWithValue(g)
    ], child: MaterialApp(home: body));
void main() {
  testWidgets('student sees only own published decision, no administration',
      (t) async {
    final w = Workspace()..role = CampusWorkspaceRole.student;
    final g = Gateway();
    await t.pumpWidget(app(w, g, const JuryPage(institutionId: 'i')));
    await t.pumpAndSettle();
    expect(find.textContaining('Aucune décision'), findsOneWidget);
    expect(find.text('Créer une session de jury'), findsNothing);
    g.state = 'published';
    await t.tap(find.byTooltip('Actualiser'));
    await t.pumpAndSettle();
    expect(find.textContaining('Réussite'), findsOneWidget);
  });
  testWidgets(
      'officer authority is verified again before lock, revoked role clears board',
      (t) async {
    final w = Workspace(), g = Gateway();
    await t.pumpWidget(
        app(w, g, const JurySessionPage(institutionId: 'i', sessionId: 's')));
    await t.pumpAndSettle();
    expect(find.text('Alice privée'), findsOneWidget);
    await t.scrollUntilVisible(
        find.text('Verrouiller la délibération'), 200,
        scrollable: find.byType(Scrollable).first);
    await t.tap(find.text('Verrouiller la délibération'));
    await t.pumpAndSettle();
    w.role = CampusWorkspaceRole.teacher;
    await t.tap(find.text('Confirmer'));
    await t.pumpAndSettle();
    expect(g.writes, 0);
    expect(find.text('Alice privée'), findsNothing);
  });
  testWidgets('a file without all its marks is postponed, with a reason',
      (t) async {
    t.view.physicalSize = const Size(900, 2400);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    final g = Gateway()
      ..late = const [
        JuryStudentView('b', 'Benoît', 'M002',
            JuryOutcomeView('deferred', 6, 10, 'Motif'), [],
            missing: ['Histologie'])
      ];
    await t.pumpWidget(app(Workspace(), g,
        const JurySessionPage(institutionId: 'i', sessionId: 's')));
    await t.pumpAndSettle();
    expect(find.text('Cotes manquantes'), findsOneWidget);
    expect(find.text('1 étudiant attend cette cote.'), findsOneWidget);
    expect(find.text('Reporté, il manque : Histologie'), findsOneWidget);
    expect(find.text('Voter'), findsNothing);
    await t.tap(find.text('Verrouiller la délibération'));
    await t.pumpAndSettle();
    expect(find.text('Reporter 1 dossier'), findsOneWidget);
    await t.enterText(find.byType(TextField), 'Copies non rendues');
    await t.tap(find.text('Valider'));
    await t.pumpAndSettle();
    await t.tap(find.text('Confirmer'));
    await t.pumpAndSettle();
    expect(g.because, 'Copies non rendues');
  });
  testWidgets('the grid ranks students and offers the honours list once locked',
      (t) async {
    final g = Gateway();
    Future<void> open() async {
      await t.pumpWidget(app(Workspace(), g,
          JuryGridPage(key: UniqueKey(), institutionId: 'i', sessionId: 's')));
      await t.pumpAndSettle();
    }

    await open();
    expect(find.textContaining('12,50 / 20'), findsOneWidget);
    expect(find.text('Enregistrer le palmarès (PDF)'), findsNothing);
    await t.tap(find.text('Alice privée'));
    await t.pumpAndSettle();
    expect(find.textContaining('Compensée'), findsOneWidget);
    g.state = 'locked';
    await open();
    expect(find.text('Enregistrer le palmarès (PDF)'), findsOneWidget);
  });
}
