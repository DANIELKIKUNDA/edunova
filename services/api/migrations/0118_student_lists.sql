-- Students who enter from a list did not apply through EduNova: they have no admission file.
ALTER TABLE student_records ALTER COLUMN admission_review_id DROP NOT NULL;
ALTER TABLE student_records ALTER COLUMN application_id DROP NOT NULL;
-- The account opened for them waits for its owner. Only a fingerprint of the code is kept.
CREATE TABLE IF NOT EXISTS account_claims(
  account_id VARCHAR(64) PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
  opened_by VARCHAR(240) NOT NULL,
  code_hash VARCHAR(64) NOT NULL UNIQUE,
  expires_at TIMESTAMPTZ NOT NULL,
  used_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL
);
