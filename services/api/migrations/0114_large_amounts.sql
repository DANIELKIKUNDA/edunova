-- Amounts are kept in hundredths: 32 bits stopped a cash drawer at 21 million francs.
ALTER TABLE admission_campaigns ALTER COLUMN application_fee_minor TYPE BIGINT;
ALTER TABLE student_fee_items ALTER COLUMN amount_minor TYPE BIGINT;
ALTER TABLE student_finance_charges ALTER COLUMN amount_minor TYPE BIGINT, ALTER COLUMN paid_minor TYPE BIGINT;
ALTER TABLE student_finance_ledger ALTER COLUMN amount_minor TYPE BIGINT;
ALTER TABLE student_finance_receipts ALTER COLUMN amount_minor TYPE BIGINT;
ALTER TABLE student_finance_cash_sessions
  ALTER COLUMN opening_float_minor TYPE BIGINT, ALTER COLUMN expected_minor TYPE BIGINT,
  ALTER COLUMN counted_minor TYPE BIGINT, ALTER COLUMN variance_minor TYPE BIGINT;
ALTER TABLE student_finance_sponsor_agreements
  ALTER COLUMN ceiling_minor TYPE BIGINT, ALTER COLUMN used_minor TYPE BIGINT;
ALTER TABLE student_finance_payment_plan_lines ALTER COLUMN amount_minor TYPE BIGINT;
ALTER TABLE payment_gateway_intents ALTER COLUMN amount_minor TYPE BIGINT;
