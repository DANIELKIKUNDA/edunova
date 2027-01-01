-- People are invited by e-mail or phone, before they have an account. Only a fingerprint of the code is kept.
CREATE TABLE IF NOT EXISTS campus_invitations(
  id VARCHAR(64) PRIMARY KEY,
  institution_id VARCHAR(64) NOT NULL REFERENCES campus_institutions(id),
  contact VARCHAR(254) NOT NULL,
  role VARCHAR(32) NOT NULL,
  unit_id VARCHAR(64),
  code_hash VARCHAR(64) NOT NULL UNIQUE,
  state VARCHAR(16) NOT NULL CHECK (state IN ('pending','accepted','cancelled')),
  expires_at TIMESTAMPTZ NOT NULL,
  invited_by VARCHAR(64) NOT NULL,
  accepted_by VARCHAR(64),
  row_version INTEGER NOT NULL DEFAULT 1,
  created_at TIMESTAMPTZ NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_campus_invitation_pending ON campus_invitations(institution_id, contact) WHERE state = 'pending';
