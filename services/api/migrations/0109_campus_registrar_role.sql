ALTER TABLE campus_memberships DROP CONSTRAINT ck_campus_membership_role;
ALTER TABLE campus_memberships ADD CONSTRAINT ck_campus_membership_role CHECK (role IN ('owner','rector','admin','academic_admin','faculty_admin','teacher','student','auditor','cashier','finance_officer','registrar'));
