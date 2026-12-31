-- Two values the application writes were refused by the database.
ALTER TABLE student_service_requests DROP CONSTRAINT IF EXISTS student_service_requests_kind_check;
ALTER TABLE student_service_requests ADD CONSTRAINT student_service_requests_kind_check
  CHECK (kind IN ('attestation','transcript','diploma','certificate','duplicate','admin_correction','appeal','other'));
ALTER TABLE candidate_application_documents DROP CONSTRAINT IF EXISTS ck_application_document_state;
ALTER TABLE candidate_application_documents ADD CONSTRAINT ck_application_document_state
  CHECK (state IN ('pending','uploaded','replaced','deleted'));
