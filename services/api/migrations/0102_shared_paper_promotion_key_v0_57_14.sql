ALTER TABLE shared_papers ADD COLUMN IF NOT EXISTS program_key VARCHAR(160) NOT NULL DEFAULT '';
ALTER TABLE shared_papers ADD COLUMN IF NOT EXISTS level_key VARCHAR(160) NOT NULL DEFAULT '';
UPDATE shared_papers SET program_key = lower(replace(program, ' ', '')), level_key = lower(replace(level, ' ', ''));
DROP INDEX IF EXISTS ix_shared_papers_promotion;
CREATE INDEX IF NOT EXISTS ix_shared_papers_promotion ON shared_papers (state, program_key, level_key);
