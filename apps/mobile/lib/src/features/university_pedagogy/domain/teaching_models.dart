/// Transient, server-authoritative projections. No local persistence.
class TeachingChoice {
  const TeachingChoice(this.id, this.label);
  final String id, label;
}

class TeachingOffering {
  const TeachingOffering(this.id, this.label, this.state, this.version);
  final String id, label, state;
  final int version;
  bool get published => state == 'published';
  bool get draft => state == 'draft';
}

class TeachingLesson {
  const TeachingLesson(this.id, this.title, this.starts, this.ends, this.state,
      this.summary, this.version);
  final String id, title, state, summary;
  final DateTime starts, ends;
  final int version;
  bool get planned => state == 'planned';
}

class TeachingTopic {
  const TeachingTopic(this.id, this.title, this.description, this.state,
      this.minutes, this.version);
  final String id, title, description, state;
  final int minutes, version;
}

class TeachingSyllabus {
  const TeachingSyllabus(this.id, this.title, this.overview, this.state,
      this.version, this.topics);
  final String id, title, overview, state;
  final int version;
  final List<TeachingTopic> topics;
  bool get draft => state == 'draft';
  bool get approved => state == 'approved';
}

class TeachingBoard {
  const TeachingBoard(
      this.offering,
      this.lessons,
      this.syllabi,
      this.activeTeachers,
      this.binding,
      this.curriculumCourses,
      this.eligibleTeachers);
  final TeachingOffering offering;
  final List<TeachingLesson> lessons;
  final List<TeachingSyllabus> syllabi;
  final Set<String> activeTeachers;
  final String? binding;
  final List<TeachingChoice> curriculumCourses, eligibleTeachers;
}

class TeachingCatalog {
  const TeachingCatalog(this.courses, this.cohorts, this.periods);
  final List<TeachingChoice> courses, cohorts, periods;
}
