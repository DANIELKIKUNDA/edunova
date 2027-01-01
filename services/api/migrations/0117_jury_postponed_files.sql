-- A jury closes without the files that still wait for marks, and says why.
ALTER TABLE jury_sessions ADD COLUMN IF NOT EXISTS deferral_reason VARCHAR(1000);
