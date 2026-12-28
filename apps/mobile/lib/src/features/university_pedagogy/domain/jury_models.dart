class JurySessionView {
  const JurySessionView(
    this.id,
    this.name,
    this.state,
    this.minCredits,
    this.quorum,
    this.version,
  );
  final String id, name, state;
  final double minCredits;
  final int quorum, version;
}

class JuryOption {
  const JuryOption(
    this.cohort,
    this.year,
    this.curriculum,
    this.cohortName,
    this.yearName,
    this.curriculumName,
  );
  final String cohort, year, curriculum, cohortName, yearName, curriculumName;
  String get label => '$cohortName • $yearName • $curriculumName';
}

class JuryOutcomeView {
  const JuryOutcomeView(this.decision, this.earned, this.required, this.reason);
  final String decision, reason;
  final double earned, required;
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
    this.votes,
  );
  final String id, name, matricule;
  final JuryOutcomeView? outcome;
  final List<JuryVoteView> votes;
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
    this.minutes,
  );
  final JurySessionView session;
  final List<JuryStudentView> students;
  final List<JuryMemberView> members, eligible;
  final JuryMinutesView? minutes;
}

class JuryHomeView {
  const JuryHomeView(this.sessions, this.options, this.decisions);
  final List<JurySessionView> sessions;
  final List<JuryOption> options;
  final List<JuryDecisionView> decisions;
}
