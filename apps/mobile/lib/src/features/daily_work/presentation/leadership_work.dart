import 'package:flutter/material.dart';

import '../../university_finance/domain/finance_models.dart';
import '../domain/daily_work.dart';
import 'daily_work_labels.dart';
import 'teaching_work.dart';

typedef KeyFigure = ({
  IconData icon,
  String value,
  String label,
  String detail,
  double? ratio
});

/// The institution at a glance: a few figures, then one line per subject stuck.
class LeadershipWorkLines {
  const LeadershipWorkLines(this.day, this.institution);
  final DayOfWork day;
  final String institution;

  List<KeyFigure> get figures {
    final o = day.overview!;
    return [
      (
        icon: Icons.groups_outlined,
        value: '${o.registered}',
        label: counted(
            o.registered, 'étudiant inscrit', 'étudiants inscrits'),
        detail: [
          if (o.registered < o.students)
            'sur ${o.students} ${counted(o.students, 'dossier actif', 'dossiers actifs')}',
          if (o.lastYear != null) '${o.lastYear} l’année passée'
        ].join(' · '),
        ratio: o.students == 0 ? null : o.registered / o.students
      ),
      (
        icon: Icons.how_to_reg_outlined,
        value: '${o.applications}',
        label: counted(o.applications, 'candidature reçue',
            'candidatures reçues'),
        detail: '${o.admitted} ${counted(o.admitted, 'admis', 'admis')}',
        ratio: null
      ),
      (
        icon: Icons.menu_book_outlined,
        value: '${o.courses}',
        label: counted(o.courses, 'cours donné', 'cours donnés'),
        detail:
            'par ${o.teachers} ${counted(o.teachers, 'enseignant', 'enseignants')}',
        ratio: null
      ),
      for (final money in o.money ?? const <MoneyOverview>[])
        (
          icon: Icons.payments_outlined,
          value: financeAmount(money.received, money.currency),
          label: 'reçus en 30 jours',
          detail: [
            '${financeAmount(money.before, money.currency)} les 30 jours d’avant',
            if (money.asked > 0) '${money.percent} % des frais de l’année réglés'
          ].join(' · '),
          ratio: money.asked == 0
              ? null
              : (money.settled / money.asked).clamp(0, 1).toDouble()
        ),
    ];
  }

  /// Ordered by what hurts students first; a subject with nothing stuck is absent.
  List<WorkLine> get stuck {
    final courses = day.courses, money = day.money, requests = day.requests;
    final admissions = day.admissions, juries = day.juries;
    return [
      if (courses != null) ...[
        ..._count(courses.marksAwaited.count, Icons.edit_note_rounded,
            'cours attend ses cotes', 'cours attendent leurs cotes',
            courses.marksAwaited.items.isEmpty ? '' : 'le plus ancien depuis ${courses.marksAwaited.items.first.days} ${counted(courses.marksAwaited.items.first.days, 'jour', 'jours')}',
            'pedagogy/$institution'),
        ..._count(courses.withoutTeacher.count, Icons.person_off_outlined,
            'cours sans enseignant', 'cours sans enseignant', '',
            'pedagogy/$institution'),
        ..._count(courses.unwrittenLessons.count, Icons.menu_book_outlined,
            'cours au cahier en retard', 'cours au cahier en retard', '',
            'pedagogy/$institution'),
      ],
      if (juries != null)
        ..._count(juries.length, Icons.gavel_outlined, 'jury en cours',
            'jurys en cours',
            {for (final j in juries) juryStepLabel(j.step)}.join(', '),
            'jury/$institution'),
      if (admissions != null) ...[
        ..._count(admissions.toCheck, Icons.fact_check_outlined,
            'candidature à vérifier', 'candidatures à vérifier',
            (admissions.oldestDays ?? 0) == 0 ? '' : 'la plus ancienne attend depuis ${admissions.oldestDays} ${counted(admissions.oldestDays!, 'jour', 'jours')}',
            'admissions/$institution/queue'),
        ..._count(admissions.toDecide, Icons.how_to_reg_outlined,
            'admission à décider', 'admissions à décider', '',
            'admissions/$institution/queue'),
      ],
      if (requests != null)
        ..._count(requests.counts.toTreat, Icons.support_agent_outlined,
            'demande au guichet', 'demandes au guichet', '',
            'help-desk/$institution'),
      if (day.registrations != null)
        ..._count(day.registrations!.missing, Icons.assignment_ind_outlined,
            'inscription à terminer', 'inscriptions à terminer', '',
            'student-records/$institution'),
      if (money != null) ...[
        ..._count(
            money.lateStudents, Icons.payments_outlined,
            'étudiant en retard de paiement', 'étudiants en retard de paiement',
            money.lateTotals.map((t) => financeAmount(t.minor, t.currency)).join(' + '),
            'finance/$institution?section=recouvrement'),
        ..._count(money.gaps.length, Icons.balance_outlined, 'écart de caisse',
            'écarts de caisse', 'ces 7 derniers jours',
            'finance/$institution?section=caisse'),
        ..._count(money.withoutAnswer + money.inDisagreement,
            Icons.sync_problem_outlined, 'paiement mobile à éclaircir',
            'paiements mobiles à éclaircir', '',
            'finance/$institution?section=mobile'),
      ],
    ];
  }

  List<WorkLine> _count(int count, IconData icon, String one, String many,
          String detail, String page) =>
      [
        if (count > 0)
          (
            icon: icon,
            title: '$count ${counted(count, one, many)}',
            subtitle: detail,
            path: '/campus/$page'
          )
      ];
}
