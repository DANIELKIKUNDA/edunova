-- A day or evening section, with its own head, faculties and programmes.
ALTER TABLE campus_academic_units DROP CONSTRAINT ck_campus_unit_kind;
ALTER TABLE campus_academic_units ADD CONSTRAINT ck_campus_unit_kind CHECK (kind IN ('campus','section','faculty','department','program'));
