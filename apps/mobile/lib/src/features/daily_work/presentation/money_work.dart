import 'package:flutter/material.dart';

import '../../university_finance/domain/finance_models.dart';
import '../domain/daily_work.dart';
import 'daily_work_labels.dart';
import 'teaching_work.dart';

/// The cash office's day: one's drawer, what looks wrong, who is late.
class MoneyWorkLines {
  const MoneyWorkLines(this.work, this.institution, this.now);
  final MoneyWork work;
  final String institution;
  final DateTime now;

  String _finance(String section) =>
      '/campus/finance/$institution?section=$section';
  String _day(DateTime date) => dayLabel(date, now).toLowerCase();
  bool _fromAnotherDay(DateTime date) => dayLabel(date, now) != 'Aujourd’hui';

  List<WorkLine> get drawer {
    final mine = work.drawer;
    if (!work.hasDrawer) return const [];
    if (mine == null) {
      return [
        (
          icon: Icons.lock_outline_rounded,
          title: 'Votre caisse est fermée',
          subtitle: 'Ouvrez-la avant d’encaisser.',
          path: _finance('caisse')
        )
      ];
    }
    final late = _fromAnotherDay(mine.openedAt);
    return [
      (
        icon: late ? Icons.warning_amber_rounded : Icons.point_of_sale_outlined,
        title: late
            ? 'Votre caisse est restée ouverte : clôturez-la'
            : 'Votre caisse est ouverte',
        subtitle:
            'Depuis ${_day(mine.openedAt)} à ${hourLabel(mine.openedAt)} · ${mine.receipts} ${counted(mine.receipts, 'reçu', 'reçus')}, ${financeAmount(mine.received, mine.currency)}',
        path: _finance('caisse')
      )
    ];
  }

  List<WorkLine> get toCheck => [
        for (final gap in work.gaps)
          (
            icon: Icons.balance_outlined,
            title:
                '${gap.gap < 0 ? 'Manquant' : 'Excédent'} de ${financeAmount(gap.gap.abs(), gap.currency)}',
            subtitle: [
              gap.cashier,
              if (gap.closedAt != null) _day(gap.closedAt!),
              if ((gap.note ?? '').isNotEmpty) gap.note!
            ].join(' · '),
            path: _finance('caisse')
          ),
        for (final open in work.openElsewhere)
          if (_fromAnotherDay(open.openedAt))
            (
              icon: Icons.lock_open_outlined,
              title: 'Caisse jamais clôturée',
              subtitle: '${open.cashier} · ouverte ${_day(open.openedAt)}',
              path: _finance('caisse')
            ),
        if (work.inDisagreement > 0)
          (
            icon: Icons.sync_problem_outlined,
            title:
                '${work.inDisagreement} ${counted(work.inDisagreement, 'paiement en désaccord', 'paiements en désaccord')}',
            subtitle: 'L’opérateur dit autre chose que notre registre.',
            path: _finance('mobile')
          ),
        if (work.withoutAnswer > 0)
          (
            icon: Icons.hourglass_bottom_rounded,
            title:
                '${work.withoutAnswer} ${counted(work.withoutAnswer, 'paiement mobile sans réponse', 'paiements mobiles sans réponse')}',
            subtitle: 'Le délai est dépassé.',
            path: _finance('mobile')
          ),
        if (work.withoutFees > 0)
          (
            icon: Icons.person_add_alt_outlined,
            title:
                '${work.withoutFees} ${counted(work.withoutFees, 'étudiant inscrit sans frais', 'étudiants inscrits sans frais')}',
            subtitle: 'Leur barème est publié mais pas encore affecté.',
            path: _finance('recouvrement')
          ),
        if (work.draftSchedules > 0)
          (
            icon: Icons.list_alt_outlined,
            title:
                '${work.draftSchedules} ${counted(work.draftSchedules, 'barème à publier', 'barèmes à publier')}',
            subtitle: 'Un barème en préparation ne s’applique à personne.',
            path: _finance('frais')
          ),
      ];

  List<({String title, String detail})> get totals => [
        for (final total in work.lateTotals)
          (
            title: financeAmount(total.minor, total.currency),
            detail: [
              for (final (i, label) in const [
                '30 jours ou moins',
                '31 à 60 jours',
                '61 à 90 jours',
                'plus de 90 jours'
              ].indexed)
                if (total.byAge[i] > 0)
                  '$label : ${financeAmount(total.byAge[i], total.currency)}'
            ].join('\n')
          )
      ];

  List<WorkLine> get late => [
        for (final item in work.late)
          (
            icon: Icons.person_outline,
            title: item.student.name,
            subtitle: [
              item.amounts
                  .map((a) => financeAmount(a.minor, a.currency))
                  .join(' + '),
              'depuis le ${_two(item.oldest.day)}/${_two(item.oldest.month)}/${item.oldest.year}'
            ].join(' · '),
            path: '${_finance('recouvrement')}&student=${item.student.id}'
          )
      ];
  String _two(int n) => n.toString().padLeft(2, '0');
}
