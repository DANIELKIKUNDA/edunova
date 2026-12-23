CREATE TABLE IF NOT EXISTS request_idempotency (
  account_id VARCHAR(64) NOT NULL,
  idempotency_key VARCHAR(128) NOT NULL,
  request_hash VARCHAR(64) NOT NULL,
  status_code INTEGER NOT NULL,
  content_type VARCHAR(120) NOT NULL,
  response_body BYTEA NOT NULL,
  created_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (account_id, idempotency_key)
);
CREATE INDEX IF NOT EXISTS ix_request_idempotency_created_at ON request_idempotency (created_at);
