import 'package:flutter/material.dart';

import '../domain/daily_work.dart';
import 'daily_work_labels.dart';
import 'teaching_work.dart';

typedef WorkGroup = ({String title, int count, List<WorkLine> lines});

/// What a dean follows: juries first, then the courses that hold them back.
class FacultyWorkLines {
  const FacultyWorkLines(this.day, this.institution);
  final DayOfWork day;
  final String institution;

  List<WorkLine> get juries => [
        for (final jury in day.juries ?? const <JuryInProgress>[])
          (
            icon: jury.myVotes > 0
                ? Icons.how_to_vote_outlined
                : Icons.gavel_outlined,
            title: jury.myVotes > 0
                ? '${jury.myVotes} ${counted(jury.myVotes, 'dossier attend votre vote', 'dossiers attendent votre vote')}'
                : juryStepLabel(jury.step),
            subtitle: [
              jury.name,
              if (jury.cohort != null) jury.cohort!,
              if (jury.filesWaiting > 0)
                '${jury.filesWaiting} ${counted(jury.filesWaiting, 'dossier sans toutes les cotes', 'dossiers sans toutes les cotes')}'
            ].join(' · '),
            path: '/campus/jury/$institution/${jury.id}'
          )
      ];

  List<WorkGroup> get courses {
    final work = day.courses;
    if (work == null) return const [];
    return [
      _group(
          'Cotes attendues',
          work.marksAwaited,
          Icons.edit_note_rounded,
          (c) => c.days == 0
              ? 'examen terminé aujourd’hui'
              : 'examen terminé depuis ${c.days} ${counted(c.days, 'jour', 'jours')}'),
      _group('Cours sans enseignant', work.withoutTeacher,
          Icons.person_off_outlined, (_) => 'personne n’est affecté'),
      _group(
          'Cahiers de cours en retard',
          work.unwrittenLessons,
          Icons.menu_book_outlined,
          (c) =>
              '${c.lessons} ${counted(c.lessons, 'séance non remplie', 'séances non remplies')}'),
    ].where((group) => group.count > 0).toList();
  }

  WorkGroup _group(String title, CourseList list, IconData icon,
          String Function(CourseToFollow) reason) =>
      (
        title: title,
        count: list.count,
        lines: [
          for (final course in list.items)
            (
              icon: icon,
              title: [course.course, if (course.cohort != null) course.cohort!]
                  .join(' · '),
              subtitle: [
                reason(course),
                if (course.teachers.isNotEmpty) course.teachers.join(', ')
              ].join(' · '),
              path: '/campus/pedagogy/$institution/${course.offeringId}'
            )
        ]
      );
}
