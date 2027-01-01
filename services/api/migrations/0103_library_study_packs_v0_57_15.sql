CREATE TABLE IF NOT EXISTS library_study_packs (
    course_id VARCHAR(64) PRIMARY KEY,
    payload_json TEXT NOT NULL,
    published_by VARCHAR(64) NOT NULL,
    published_at TIMESTAMPTZ NOT NULL
);

ALTER TABLE library_courses ADD COLUMN IF NOT EXISTS faculty_domain_key VARCHAR(120) NOT NULL DEFAULT '';
ALTER TABLE library_courses ADD COLUMN IF NOT EXISTS program_key VARCHAR(160) NOT NULL DEFAULT '';
ALTER TABLE library_courses ADD COLUMN IF NOT EXISTS level_key VARCHAR(80) NOT NULL DEFAULT '';
ALTER TABLE library_courses ADD COLUMN IF NOT EXISTS semester_key VARCHAR(80) NOT NULL DEFAULT '';
UPDATE library_courses SET
    faculty_domain_key = lower(replace(faculty_domain, ' ', '')),
    program_key = lower(replace(program, ' ', '')),
    level_key = lower(replace(level, ' ', '')),
    semester_key = lower(replace(semester, ' ', ''));
CREATE INDEX IF NOT EXISTS ix_library_courses_promotion ON library_courses (program_key, level_key);
