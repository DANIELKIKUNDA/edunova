import 'package:flutter/material.dart';

import '../../student_overview/presentation/student_overview_labels.dart';
import '../domain/daily_work.dart';
import 'daily_work_labels.dart';
import 'teaching_work.dart';

/// The student's day, in the order it matters: settle, hand in, prepare, read.
class LearningWorkLines {
  const LearningWorkLines(this.work, this.institution, this.now);
  final LearningWork work;
  final String institution;
  final DateTime now;

  String _assessments(String offering) =>
      '/campus/pedagogy/$institution/$offering/assessments';

  List<WorkLine> get lessons => lessonLines(work.lessons, institution, now);

  List<WorkLine> get attention => [
        for (final point in work.attention)
          (
            icon: point.blocking
                ? Icons.block_rounded
                : Icons.info_outline_rounded,
            title: attentionTitle(point),
            subtitle: attentionEffect(point),
            path: '/campus/my-student-overview/$institution'
          )
      ];

  List<WorkLine> get works => [
        for (final item in work.works)
          (
            icon: item.due.isBefore(now)
                ? Icons.running_with_errors_outlined
                : Icons.assignment_outlined,
            title: item.title,
            subtitle: [
              item.course,
              if (item.due.isBefore(now))
                'en retard, encore accepté'
              else
                'pour ${dayLabel(item.due, now).toLowerCase()} à ${hourLabel(item.due)}'
            ].join(' · '),
            path:
                '/campus/tp/$institution/${item.assignmentId}?offering=${item.offeringId}'
          )
      ];

  List<WorkLine> get exams => [
        for (final exam in work.exams)
          (
            icon: Icons.event_note_outlined,
            title: '${exam.title} · ${exam.course}',
            subtitle: [
              '${dayLabel(exam.starts, now)} à ${hourLabel(exam.starts)}',
              if ((exam.room ?? '').isNotEmpty) exam.room!
            ].join(' · '),
            path: _assessments(exam.offeringId)
          )
      ];

  List<WorkLine> get results => [
        for (final result in work.results)
          (
            icon: Icons.grading_outlined,
            title: result.course,
            subtitle: '${plainNumber(result.percent / 5)} / 20',
            path: _assessments(result.offeringId)
          )
      ];
}
