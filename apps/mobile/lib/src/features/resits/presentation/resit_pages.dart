import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../admissions/presentation/admission_providers.dart';
import '../../campus/domain/campus_workspace.dart';
import '../../university_pedagogy/domain/teaching_models.dart';
import '../../university_pedagogy/presentation/secure_board.dart';
import '../application/resit_ports.dart';
import '../domain/resit_models.dart';
import '../infrastructure/api_resits.dart';

final _api = Provider<ApiResits>(
    (ref) => ApiResits(ref.watch(admissionTransportProvider)));
final resitQueriesProvider = Provider<ResitQueries>((ref) => ref.watch(_api));
final resitCommandsProvider = Provider<ResitCommands>((ref) => ref.watch(_api));

bool _mayOpen(CampusWorkspace w) =>
    w.role == CampusWorkspaceRole.student ||
    staffFor(w, 'jury.view') ||
    staffFor(w, 'marks.enter');

String _credits(double n) =>
    n == n.roundToDouble() ? '${n.round()}' : '$n'.replaceAll('.', ',');

/// Sheets to fill for the staff; dates, marks and debts for a student.
class ResitsPage extends ConsumerStatefulWidget {
  const ResitsPage({super.key, required this.institutionId});
  final String institutionId;
  @override
  ConsumerState<ResitsPage> createState() => _ResitsState();
}

class _ResitsState extends SecureBoardState<ResitsPage, ResitHome> {
  @override
  String get institution => widget.institutionId;
  @override
  String get title => 'Rattrapages';
  @override
  bool allowedIn(CampusWorkspace w) => _mayOpen(w);
  @override
  Future<ResitHome> readBoard(CampusWorkspace w) => ref
      .read(resitQueriesProvider)
      .home(institution, student: w.role == CampusWorkspaceRole.student);

  @override
  List<Widget> content(ResitHome b, CampusWorkspace w) =>
      w.role == CampusWorkspaceRole.student ? _mine(b) : _sheets(b);

  List<Widget> _sheets(ResitHome b) => [
        if (b.sessions.isEmpty)
          card(
              'Aucun rattrapage en cours. Il se prépare depuis un jury dont les décisions sont publiées.'),
        for (final s in b.sessions) ...[
          section('${s.name} • ${s.cohort}', Icons.replay_rounded),
          for (final c in s.courses)
            Card(
                child: ListTile(
                    leading: Icon(c.published
                        ? Icons.check_circle_outline
                        : Icons.edit_note_rounded),
                    title: Text(c.title),
                    subtitle: Text([
                      if (c.published)
                        'Cotes publiées'
                      else
                        '${c.filled} sur ${c.students} ${c.students == 1 ? 'étudiant coté' : 'étudiants cotés'}',
                      if (!c.published)
                        c.starts == null
                            ? 'date à fixer'
                            : displayTime(context, c.starts!),
                      if (!c.published && c.room != null) c.room!,
                    ].join(' • ')),
                    trailing: const Icon(Icons.chevron_right),
                    onTap: () async {
                      await context.push(
                          '/campus/resits/${Uri.encodeComponent(institution)}/${Uri.encodeComponent(c.id)}');
                      if (mounted) await reload();
                    })),
        ],
      ];

  List<Widget> _mine(ResitHome b) => [
        if (b.owed.isEmpty && b.mine.isEmpty)
          card('Vous n’avez aucun cours à repasser.'),
        for (final o in b.owed) ...[
          section(o.carried ? 'Mes crédits en dette' : 'Mes cours à repasser',
              Icons.pending_actions_outlined),
          Card(
              child: Column(children: [
            for (final c in o.courses)
              ListTile(
                  title: Text(c.title),
                  subtitle: Text('${_credits(c.credits)} crédits'),
                  trailing: Text(twentieth(c.mark))),
          ])),
        ],
        if (b.mine.isNotEmpty) section('Mes rattrapages', Icons.event_outlined),
        for (final m in b.mine)
          Card(
              child: ListTile(
                  leading: Icon(!m.published
                      ? Icons.schedule_rounded
                      : m.passed == true
                          ? Icons.check_circle_outline
                          : Icons.cancel_outlined),
                  title: Text(m.title),
                  subtitle: Text([
                    m.session,
                    'première cote : ${twentieth(m.first)}',
                    if (!m.published) ...[
                      m.starts == null
                          ? 'date à venir'
                          : displayTime(context, m.starts!),
                      if (m.room != null) m.room!,
                    ] else if (m.absent)
                      'absent au rattrapage'
                    else
                      'rattrapage : ${twentieth(m.obtained!)}',
                  ].join(' • ')),
                  trailing: m.retained == null
                      ? null
                      : Text(twentieth(m.retained!),
                          style:
                              const TextStyle(fontWeight: FontWeight.w800)))),
      ];
}

class ResitSheetPage extends ConsumerStatefulWidget {
  const ResitSheetPage(
      {super.key, required this.institutionId, required this.courseId});
  final String institutionId, courseId;
  @override
  ConsumerState<ResitSheetPage> createState() => _ResitSheetState();
}

class _ResitSheetState extends SecureBoardState<ResitSheetPage, ResitSheet> {
  @override
  String get institution => widget.institutionId;
  @override
  String get title => 'Fiche de rattrapage';
  @override
  bool allowedIn(CampusWorkspace w) =>
      w.role != CampusWorkspaceRole.student && _mayOpen(w);
  @override
  Future<ResitSheet> readBoard(CampusWorkspace w) =>
      ref.read(resitQueriesProvider).sheet(institution, widget.courseId);
  ResitCommands get _write => ref.read(resitCommandsProvider);

  Future<void> _plan(ResitSheet b) async {
    final now = DateTime.now(), before = b.course.starts;
    final day = await showDatePicker(
        context: context,
        initialDate: before == null || before.isBefore(now) ? now : before,
        firstDate: DateUtils.dateOnly(now),
        lastDate: now.add(const Duration(days: 400)));
    if (day == null || !mounted) return;
    final hour = await showTimePicker(
        context: context,
        initialTime: before == null
            ? const TimeOfDay(hour: 8, minute: 0)
            : TimeOfDay.fromDateTime(before));
    if (hour == null || !mounted) return;
    final v = await fields('Où aura lieu l’examen ?', ['Salle'],
        initial: [b.course.room ?? '']);
    if (v == null || !mounted) return;
    await perform(() => _write.plan(
        institution,
        b.course,
        DateTime(day.year, day.month, day.day, hour.hour, hour.minute),
        v[0]));
  }

  Future<void> _mark(ResitLine line) async {
    final came = await pick(line.name, const [
      TeachingChoice('present', 'Présent : écrire la cote'),
      TeachingChoice('absent', 'Absent : garder la première cote'),
    ]);
    if (came == null || !mounted) return;
    double? obtained;
    if (came == 'present') {
      final v = await fields(line.name, ['Cote sur 20'], initial: [
        line.obtained == null
            ? ''
            : twentieth(line.obtained!).split('/').first
      ]);
      if (v == null || !mounted) return;
      obtained = double.tryParse(v[0].replaceAll(',', '.'));
      if (obtained == null || !(obtained >= 0 && obtained <= 20)) {
        invalid('La cote doit être comprise entre 0 et 20.');
        return;
      }
    }
    await perform(
        () => _write.mark(institution, widget.courseId, line, obtained));
  }

  Future<void> _publish(ResitSheet b) async {
    if (await confirm(
            'Publier les cotes de ${b.course.title} ? Les étudiants les verront, et elles ne pourront plus changer.') &&
        mounted) {
      await perform(() => _write.publish(institution, b.course));
    }
  }

  @override
  List<Widget> content(ResitSheet b, CampusWorkspace w) {
    final c = b.course;
    return [
      section(c.title, Icons.replay_rounded),
      card([
        b.session.name,
        'réussite : ${twentieth(b.session.passMark)}',
        keptMarkLabel(b.session.kept),
        c.starts == null
            ? 'date à fixer'
            : 'examen : ${displayTime(context, c.starts!)}',
        if (c.room != null) c.room!,
      ].join(' • ')),
      if (c.published)
        card('Cotes publiées : elles ne changent plus.')
      else
        Wrap(spacing: 8, runSpacing: 8, children: [
          if (b.mayPlan)
            action(c.starts == null ? 'Fixer la date' : 'Changer la date',
                Icons.event_outlined, () => _plan(b)),
          if (b.mayPublish && b.waiting == 0)
            action('Publier les cotes', Icons.publish_outlined,
                () => _publish(b)),
        ]),
      if (!c.published && b.waiting > 0)
        card(b.waiting == 1
            ? 'Il manque encore une cote avant de publier.'
            : 'Il manque encore ${b.waiting} cotes avant de publier.'),
      for (final line in b.lines)
        Card(
            child: ListTile(
                title: Text(line.name),
                subtitle: Text([
                  line.matricule,
                  'première cote : ${twentieth(line.first)}',
                  if (line.absent)
                    'absent'
                  else if (line.obtained != null)
                    'rattrapage : ${twentieth(line.obtained!)}',
                ].join(' • ')),
                trailing: line.retained == null
                    ? (b.mayEnter && !c.published
                        ? const Icon(Icons.edit_outlined)
                        : null)
                    : Text(twentieth(line.retained!),
                        style: TextStyle(
                            fontSize: 15,
                            fontWeight: FontWeight.w800,
                            color: line.passed == true
                                ? null
                                : Theme.of(context).colorScheme.error)),
                onTap: b.mayEnter && !c.published && !busy
                    ? () => _mark(line)
                    : null)),
    ];
  }
}
