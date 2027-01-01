-- One file and one number for life: each programme followed is a cycle of the file.
ALTER TABLE student_records ADD COLUMN IF NOT EXISTS cycle INTEGER NOT NULL DEFAULT 1 CHECK (cycle >= 1);
ALTER TABLE student_academic_registrations ADD COLUMN IF NOT EXISTS cycle INTEGER NOT NULL DEFAULT 1 CHECK (cycle >= 1);
-- What was recognised, and the degree, belong to the cycle they were earned in.
ALTER TABLE recognised_prior_credits ADD COLUMN IF NOT EXISTS cycle INTEGER NOT NULL DEFAULT 1 CHECK (cycle >= 1);
ALTER TABLE degree_awards ADD COLUMN IF NOT EXISTS cycle INTEGER NOT NULL DEFAULT 1 CHECK (cycle >= 1);
DROP INDEX IF EXISTS uq_degree_standing;
CREATE UNIQUE INDEX IF NOT EXISTS uq_degree_standing_cycle ON degree_awards(student_id, cycle) WHERE state = 'conferred';
