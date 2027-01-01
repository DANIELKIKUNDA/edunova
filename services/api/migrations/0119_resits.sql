-- A course may be assessed again: every attempt is kept, the last one carries the mark retained.
ALTER TABLE academic_published_course_results ADD COLUMN IF NOT EXISTS attempt INTEGER NOT NULL DEFAULT 1 CHECK (attempt >= 1);
ALTER TABLE academic_published_course_results ADD COLUMN IF NOT EXISTS obtained_percent DOUBLE PRECISION;
ALTER TABLE academic_published_course_results DROP CONSTRAINT IF EXISTS uq_academic_published_course_result_registration;
ALTER TABLE academic_published_course_results ADD CONSTRAINT uq_academic_published_course_result_attempt UNIQUE (course_registration_id, attempt);
-- A jury judges the marks known at its sitting: 1 for the first session, more after resits.
ALTER TABLE jury_sessions ADD COLUMN IF NOT EXISTS sitting INTEGER NOT NULL DEFAULT 1 CHECK (sitting >= 1);
ALTER TABLE jury_outcomes DROP CONSTRAINT IF EXISTS jury_outcomes_decision_check;
ALTER TABLE jury_outcomes ADD CONSTRAINT jury_outcomes_decision_check CHECK (decision IN ('pass','carry','retake','deferred'));
CREATE TABLE IF NOT EXISTS resit_sessions (
  id VARCHAR(64) PRIMARY KEY,
  institution_id VARCHAR(64) NOT NULL,
  jury_session_id VARCHAR(64) NOT NULL UNIQUE REFERENCES jury_sessions(id),
  cohort_id VARCHAR(64) NOT NULL,
  academic_year_id VARCHAR(64) NOT NULL,
  semesters VARCHAR(400) NOT NULL,
  name VARCHAR(160) NOT NULL,
  sitting INTEGER NOT NULL CHECK (sitting >= 2),
  pass_mark DOUBLE PRECISION NOT NULL,
  kept_mark VARCHAR(16) NOT NULL CHECK (kept_mark IN ('best','last','capped')),
  created_by VARCHAR(64) NOT NULL,
  created_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_resit_sessions_institution_id ON resit_sessions(institution_id);
CREATE INDEX IF NOT EXISTS ix_resit_sessions_cohort_id ON resit_sessions(cohort_id);
CREATE TABLE IF NOT EXISTS resit_courses (
  id VARCHAR(64) PRIMARY KEY,
  session_id VARCHAR(64) NOT NULL REFERENCES resit_sessions(id),
  institution_id VARCHAR(64) NOT NULL,
  curriculum_course_id VARCHAR(64) NOT NULL,
  offering_id VARCHAR(64) NOT NULL,
  title VARCHAR(320) NOT NULL,
  starts_at TIMESTAMPTZ,
  room VARCHAR(160),
  published_at TIMESTAMPTZ,
  published_by VARCHAR(64),
  row_version INTEGER NOT NULL,
  CONSTRAINT uq_resit_course UNIQUE (session_id, curriculum_course_id, offering_id)
);
CREATE INDEX IF NOT EXISTS ix_resit_courses_session_id ON resit_courses(session_id);
CREATE INDEX IF NOT EXISTS ix_resit_courses_institution_id ON resit_courses(institution_id);
CREATE TABLE IF NOT EXISTS resit_entries (
  id VARCHAR(64) PRIMARY KEY,
  course_id VARCHAR(64) NOT NULL REFERENCES resit_courses(id),
  student_id VARCHAR(64) NOT NULL,
  student_account_id VARCHAR(64) NOT NULL,
  course_registration_id VARCHAR(64) NOT NULL,
  first_mark DOUBLE PRECISION NOT NULL,
  obtained DOUBLE PRECISION,
  absent BOOLEAN NOT NULL DEFAULT FALSE,
  entered_by VARCHAR(64),
  row_version INTEGER NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL,
  CONSTRAINT uq_resit_entry UNIQUE (course_id, course_registration_id)
);
CREATE INDEX IF NOT EXISTS ix_resit_entries_course_id ON resit_entries(course_id);
CREATE INDEX IF NOT EXISTS ix_resit_entries_student_id ON resit_entries(student_id);
