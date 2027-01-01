CREATE TABLE IF NOT EXISTS shared_papers (
  id VARCHAR(64) PRIMARY KEY,
  contributor_id VARCHAR(64) NOT NULL,
  kind VARCHAR(32) NOT NULL,
  title VARCHAR(240) NOT NULL,
  course_label VARCHAR(160) NOT NULL,
  program VARCHAR(160) NOT NULL,
  level VARCHAR(160) NOT NULL,
  academic_year VARCHAR(40) NOT NULL,
  checksum VARCHAR(64) NOT NULL,
  mime_type VARCHAR(120) NOT NULL,
  size_bytes INTEGER NOT NULL,
  submitted_at TIMESTAMPTZ NOT NULL,
  state VARCHAR(16) NOT NULL,
  reviewer_id VARCHAR(64),
  review_note TEXT NOT NULL DEFAULT '',
  reviewed_at TIMESTAMPTZ,
  row_version INTEGER NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_shared_papers_live_checksum ON shared_papers (checksum) WHERE state <> 'rejected';
CREATE INDEX IF NOT EXISTS ix_shared_papers_promotion ON shared_papers (state, program, level);
CREATE INDEX IF NOT EXISTS ix_shared_papers_contributor_id ON shared_papers (contributor_id);
