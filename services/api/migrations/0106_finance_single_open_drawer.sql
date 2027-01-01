CREATE UNIQUE INDEX uq_finance_one_open_cash ON student_finance_cash_sessions(institution_id,cashier_id) WHERE state='open';
