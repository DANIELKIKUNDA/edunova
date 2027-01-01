-- Preserve uncertain historical arrangements as NULL, never infer a mixed currency.
ALTER TABLE student_finance_payment_plans ADD COLUMN IF NOT EXISTS currency VARCHAR(8);
UPDATE student_finance_payment_plans p SET currency = c.currency
FROM (SELECT institution_id, student_id, registration_id, MIN(currency) AS currency
      FROM student_finance_charges GROUP BY institution_id, student_id, registration_id
      HAVING COUNT(DISTINCT currency) = 1) c
WHERE p.currency IS NULL AND p.institution_id=c.institution_id AND p.student_id=c.student_id
AND p.registration_id=c.registration_id;
