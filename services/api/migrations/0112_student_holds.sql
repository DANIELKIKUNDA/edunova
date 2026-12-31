-- Holds placed by hand and waivers. The policy now lists [situation, process] pairs.
UPDATE student_hold_rules SET blocked_json =
    COALESCE((SELECT json_agg(json_build_array('payment_overdue', value)) FROM json_array_elements_text(blocked_json::json))::text, '[]');
CREATE TABLE IF NOT EXISTS student_holds (
    id VARCHAR(64) PRIMARY KEY,
    institution_id VARCHAR(64) NOT NULL REFERENCES campus_institutions(id),
    student_id VARCHAR(64) NOT NULL REFERENCES student_records(id),
    reason VARCHAR(300) NOT NULL,
    processes_json TEXT NOT NULL,
    placed_by VARCHAR(64) NOT NULL,
    placed_at TIMESTAMPTZ NOT NULL,
    expires_on DATE,
    released_by VARCHAR(64),
    released_at TIMESTAMPTZ,
    release_note VARCHAR(300),
    CHECK ((released_at IS NULL) = (released_by IS NULL))
);
CREATE INDEX IF NOT EXISTS ix_student_holds_student_id ON student_holds (student_id);
CREATE TABLE IF NOT EXISTS student_hold_waivers (
    id VARCHAR(64) PRIMARY KEY,
    institution_id VARCHAR(64) NOT NULL REFERENCES campus_institutions(id),
    student_id VARCHAR(64) NOT NULL REFERENCES student_records(id),
    processes_json TEXT NOT NULL,
    reason VARCHAR(300) NOT NULL,
    until_date DATE NOT NULL,
    granted_by VARCHAR(64) NOT NULL,
    granted_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_student_hold_waivers_student_id ON student_hold_waivers (student_id);
