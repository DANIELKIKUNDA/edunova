-- Preserve existing evidence and allow a new immutable snapshot after correction.
-- The original PostgreSQL constraint is anonymous in migration 0058.
ALTER TABLE candidate_submission_snapshots
    DROP CONSTRAINT IF EXISTS candidate_submission_snapshots_application_id_key;
CREATE UNIQUE INDEX IF NOT EXISTS uq_application_snapshot_version
    ON candidate_submission_snapshots (application_id, row_version);
