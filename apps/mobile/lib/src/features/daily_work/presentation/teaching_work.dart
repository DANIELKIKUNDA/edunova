import 'package:flutter/material.dart';

import '../domain/daily_work.dart';
import 'daily_work_labels.dart';

typedef WorkLine = ({
  IconData icon,
  String title,
  String subtitle,
  String path
});

/// The lesson opens on its attendance: called by the teacher, signed by the student.
List<WorkLine> lessonLines(
        List<Lesson> lessons, String institution, DateTime now) =>
    [
      for (final lesson in lessons)
        (
          icon: Icons.schedule_outlined,
          title: lesson.course,
          subtitle:
              '${dayLabel(lesson.starts, now)}, ${hourLabel(lesson.starts)} – ${hourLabel(lesson.ends)} · ${lesson.title}',
          path: '/campus/pedagogy/$institution/attendance/${lesson.id}'
        )
    ];

/// One line per thing to do in the teacher's own courses, straight to the page
/// where it is done.
class TeachingWorkLines {
  const TeachingWorkLines(this.work, this.institution, this.now);
  final TeachingWork work;
  final String institution;
  final DateTime now;

  String _course(String offering) => '/campus/pedagogy/$institution/$offering';
  String _attendance(String lesson) =>
      '/campus/pedagogy/$institution/attendance/$lesson';

  List<WorkLine> get lessons => lessonLines(work.lessons, institution, now);

  List<WorkLine> get toDo => [
        for (final item in work.copies ?? const <CopiesToGrade>[])
          (
            icon: Icons.rate_review_outlined,
            title:
                '${item.copies} ${counted(item.copies, 'copie à corriger', 'copies à corriger')}',
            subtitle: '${item.title} · ${item.course}',
            path: '/campus/tp/$institution/${item.assignmentId}'
          ),
        for (final item in work.marks ?? const <MarksToComplete>[])
          (
            icon: Icons.edit_note_rounded,
            title:
                '${item.missing} ${counted(item.missing, 'cote manquante', 'cotes manquantes')}',
            subtitle: '${item.title} · ${item.course}',
            path: '${_course(item.offeringId)}/assessments'
          ),
        for (final item in work.absences ?? const <AbsencesToDecide>[])
          (
            icon: Icons.event_busy_outlined,
            title:
                '${item.requests} ${counted(item.requests, 'justificatif d’absence', 'justificatifs d’absence')}',
            subtitle: item.course,
            path: _attendance(item.lessonId)
          ),
        for (final lesson in work.reports ?? const <Lesson>[])
          (
            icon: Icons.menu_book_outlined,
            title: 'Cahier de cours à remplir',
            subtitle:
                '${lesson.title}, ${dayLabel(lesson.starts, now).toLowerCase()} · ${lesson.course}',
            path: _course(lesson.offeringId)
          ),
      ];
}
