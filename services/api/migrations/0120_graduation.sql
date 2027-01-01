-- The end of a programme: the register of degrees, and the credits recognised from before EduNova.
CREATE TABLE IF NOT EXISTS degree_awards (
  id VARCHAR(64) PRIMARY KEY,
  institution_id VARCHAR(64) NOT NULL,
  student_id VARCHAR(64) NOT NULL,
  program_unit_id VARCHAR(64) NOT NULL,
  cohort_id VARCHAR(64) NOT NULL,
  academic_year_id VARCHAR(64) NOT NULL,
  register_year INTEGER NOT NULL,
  register_rank INTEGER NOT NULL CHECK (register_rank >= 1),
  grade VARCHAR(16) NOT NULL CHECK (grade IN ('bachelor','master','doctorate','other')),
  title VARCHAR(200) NOT NULL,
  conferred_on DATE NOT NULL,
  credits_earned DOUBLE PRECISION NOT NULL,
  credits_required DOUBLE PRECISION NOT NULL,
  average DOUBLE PRECISION,
  honour VARCHAR(80),
  evidence_hash VARCHAR(64) NOT NULL,
  state VARCHAR(16) NOT NULL CHECK (state IN ('conferred','withdrawn')),
  conferred_by VARCHAR(64) NOT NULL,
  created_at TIMESTAMPTZ NOT NULL,
  withdrawn_by VARCHAR(64),
  withdrawn_at TIMESTAMPTZ,
  withdrawal_reason VARCHAR(1000),
  CONSTRAINT uq_degree_register UNIQUE (institution_id, register_year, register_rank)
);
CREATE INDEX IF NOT EXISTS ix_degree_awards_institution_id ON degree_awards(institution_id);
CREATE INDEX IF NOT EXISTS ix_degree_awards_student_id ON degree_awards(student_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_degree_standing ON degree_awards(student_id, program_unit_id) WHERE state = 'conferred';
CREATE TABLE IF NOT EXISTS degree_registers (
  institution_id VARCHAR(64) NOT NULL,
  register_year INTEGER NOT NULL,
  opened_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (institution_id, register_year)
);
CREATE TABLE IF NOT EXISTS recognised_prior_credits (
  id VARCHAR(64) PRIMARY KEY,
  institution_id VARCHAR(64) NOT NULL,
  student_id VARCHAR(64) NOT NULL,
  credits DOUBLE PRECISION NOT NULL CHECK (credits >= 0),
  reason VARCHAR(1000) NOT NULL,
  recognised_by VARCHAR(64) NOT NULL,
  recognised_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_recognised_prior_credits_institution_id ON recognised_prior_credits(institution_id);
CREATE INDEX IF NOT EXISTS ix_recognised_prior_credits_student_id ON recognised_prior_credits(student_id);
-- A diploma rests on a line of the register; the office prepares a whole promotion without a request from each student.
ALTER TABLE official_documents ALTER COLUMN service_request_id DROP NOT NULL;
ALTER TABLE official_documents ADD COLUMN IF NOT EXISTS award_id VARCHAR(64) REFERENCES degree_awards(id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_official_standing_diploma ON official_documents(award_id) WHERE state = 'issued';
