class JurySessionView {
  const JurySessionView(
    this.id,
    this.name,
    this.state,
    this.minCredits,
    this.quorum,
    this.version, {
    this.lmd = false,
    this.postponedBecause,
    this.place = '',
  });

  /// Promotion and year: sessions often share a name.
  final String place;
  final String id, name, state;
  final double minCredits;
  final int quorum, version;

  /// Judged with LMD rules: averages, compensation, grid and honours list.
  final bool lmd;

  /// Why some files were left for a later session.
  final String? postponedBecause;
}

class JuryOption {
  const JuryOption(
    this.cohort,
    this.year,
    this.curriculum,
    this.cohortName,
    this.yearName,
    this.curriculumName, {
    this.afterResits = false,
  });

  /// Resits exist for this promotion: the next jury is a second session.
  final bool afterResits;
  final String cohort, year, curriculum, cohortName, yearName, curriculumName;
  String get label => '$cohortName • $yearName • $curriculumName';
}

class JuryOutcomeView {
  const JuryOutcomeView(
    this.decision,
    this.earned,
    this.required,
    this.reason, {
    this.average,
    this.honour,
  });
  final String decision, reason;
  final double earned, required;
  final double? average;
  final String? honour;
}

class JuryMemberView {
  const JuryMemberView(
    this.accountId,
    this.name,
    this.role,
    this.voting,
    this.active,
  );
  final String accountId, name, role;
  final bool voting, active;
}

class JuryVoteView {
  const JuryVoteView(this.accountId, this.choice, this.rationale);
  final String accountId, choice, rationale;
}

class JuryStudentView {
  const JuryStudentView(
    this.id,
    this.name,
    this.matricule,
    this.outcome,
    this.votes, {
    this.missing = const [],
    this.again = const [],
  });
  final String id, name, matricule;
  final JuryOutcomeView? outcome;
  final List<JuryVoteView> votes;

  /// Courses whose final mark has not arrived.
  final List<String> missing;

  /// Courses this decision sends back to an examination.
  final List<String> again;

  /// Nothing to judge yet: this file waits for marks.
  bool get postponed => outcome?.decision == 'deferred';
  bool get complete => outcome != null && !postponed;
}

class JuryDecisionView {
  const JuryDecisionView(this.session, this.outcome);
  final JurySessionView session;
  final JuryOutcomeView outcome;
}

class JuryMinutesView {
  const JuryMinutesView(this.digest, this.outcomeCount);
  final String digest;
  final int outcomeCount;
}

class JuryBoard {
  const JuryBoard(
    this.session,
    this.students,
    this.members,
    this.eligible,
    this.minutes, {
    this.waiting = 0,
    this.resitsReady = false,
  });

  /// Official decisions, students to assess again, and no resit opened yet.
  final bool resitsReady;
  final JurySessionView session;
  final List<JuryStudentView> students;
  final List<JuryMemberView> members, eligible;
  final JuryMinutesView? minutes;

  /// Files without all their marks, and students nobody has looked at.
  final int waiting;

  /// How many students wait for each course, the most awaited first.
  List<(String, int)> get awaitedCourses {
    final counts = <String, int>{};
    for (final student in students) {
      for (final course in student.missing.toSet()) {
        counts[course] = (counts[course] ?? 0) + 1;
      }
    }
    return [for (final e in counts.entries) (e.key, e.value)]
      ..sort((a, b) => b.$2 != a.$2 ? b.$2 - a.$2 : a.$1.compareTo(b.$1));
  }
}

class JuryHomeView {
  const JuryHomeView(this.sessions, this.options, this.decisions);
  final List<JurySessionView> sessions;
  final List<JuryOption> options;
  final List<JuryDecisionView> decisions;
}

/// The institution's own rules, chosen for each deliberation.
class JuryRules {
  const JuryRules({
    required this.semesters,
    required this.inUnit,
    required this.inSemester,
    required this.honours,
    this.eliminatory,
    this.debt = 0,
  });

  /// Missing credits that do not stop a student from moving on.
  final double debt;
  final List<int> semesters;
  final bool inUnit, inSemester;
  final String honours;
  final double? eliminatory;
}

class JuryUnitView {
  const JuryUnitView(this.code, this.average, this.outcome, this.courses);
  final String code, outcome;
  final double? average;

  /// Course title and mark out of 20, when there is one.
  final List<(String, double?)> courses;
}

class JuryGridRow {
  const JuryGridRow({
    required this.rank,
    required this.name,
    required this.matricule,
    required this.average,
    required this.earned,
    required this.credits,
    required this.decision,
    required this.honour,
    required this.units,
  });
  final int? rank;
  final String name, matricule, decision;
  final double? average;
  final double earned, credits;
  final String? honour;
  final List<JuryUnitView> units;
}

class JuryGrid {
  const JuryGrid(this.session, this.rows);
  final JurySessionView session;
  final List<JuryGridRow> rows;
}
