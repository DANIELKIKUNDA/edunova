-- Rules chosen for a deliberation are kept with it; older sessions have none.
ALTER TABLE jury_sessions ADD COLUMN IF NOT EXISTS rules_json TEXT;
ALTER TABLE jury_outcomes ADD COLUMN IF NOT EXISTS average DOUBLE PRECISION;
ALTER TABLE jury_outcomes ADD COLUMN IF NOT EXISTS honour VARCHAR(40);
