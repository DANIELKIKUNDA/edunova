-- Roles as each institution names and tunes them, extra functions, and what a debt blocks.
CREATE TABLE IF NOT EXISTS access_profiles (
    institution_id VARCHAR(64) NOT NULL REFERENCES campus_institutions(id),
    key VARCHAR(64) NOT NULL,
    title VARCHAR(80) NOT NULL,
    permissions_json TEXT NOT NULL,
    custom BOOLEAN NOT NULL,
    row_version INTEGER NOT NULL CHECK (row_version > 0),
    updated_by VARCHAR(64) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (institution_id, key)
);
CREATE TABLE IF NOT EXISTS access_assignments (
    id VARCHAR(64) PRIMARY KEY,
    institution_id VARCHAR(64) NOT NULL,
    account_id VARCHAR(64) NOT NULL,
    profile_key VARCHAR(64) NOT NULL,
    unit_id VARCHAR(64),
    assigned_by VARCHAR(64) NOT NULL,
    assigned_at TIMESTAMPTZ NOT NULL,
    FOREIGN KEY (institution_id, profile_key) REFERENCES access_profiles(institution_id, key)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_access_assignment
    ON access_assignments (institution_id, account_id, profile_key, COALESCE(unit_id, ''));
CREATE INDEX IF NOT EXISTS ix_access_assignments_account ON access_assignments (institution_id, account_id);
CREATE TABLE IF NOT EXISTS student_hold_rules (
    institution_id VARCHAR(64) PRIMARY KEY REFERENCES campus_institutions(id),
    blocked_json TEXT NOT NULL,
    row_version INTEGER NOT NULL CHECK (row_version > 0),
    updated_by VARCHAR(64) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);
