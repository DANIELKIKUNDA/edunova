#!/bin/sh
# Applies each migration exactly once. A file and its ledger row are committed
# together, so a failed migration leaves nothing behind and can be run again.
set -eu
dir="${MIGRATIONS_DIR:-services/api/migrations}"

run() {
  if [ -n "${DATABASE_URL:-}" ]; then psql "$DATABASE_URL" --set=ON_ERROR_STOP=1 -qtA "$@"
  else psql --set=ON_ERROR_STOP=1 -qtA "$@"; fi
}
record() { echo "INSERT INTO schema_migrations(filename) VALUES ('$1') ON CONFLICT DO NOTHING"; }

: "${DATABASE_URL:-${PGHOST:?DATABASE_URL or PGHOST required}}"
run -c "SET client_min_messages=warning" -c "CREATE TABLE IF NOT EXISTS schema_migrations (filename text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"

applied=$(run -c "SELECT count(*) FROM schema_migrations")
if [ "$applied" = 0 ]; then
  existing=$(run -c "SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_name<>'schema_migrations'")
  if [ "$existing" != 0 ]; then
    # A database migrated before the ledger existed: the operator states the last
    # migration it already has. Guessing would skip or repeat schema changes.
    last="${MIGRATIONS_BASELINE:-}"
    if [ -z "$last" ] || [ ! -f "$dir/$last" ]; then
      echo "Database has tables but no migration ledger. Set MIGRATIONS_BASELINE to the last applied migration file name." >&2
      exit 1
    fi
    for f in "$dir"/*.sql; do
      name=$(basename "$f")
      run -c "$(record "$name")"
      [ "$name" != "$last" ] || break
    done
  fi
fi

for f in "$dir"/*.sql; do
  name=$(basename "$f")
  [ "$(run -c "SELECT count(*) FROM schema_migrations WHERE filename='$name'")" = 0 ] || continue
  echo "Applying $name"
  run --single-transaction --file="$f" -c "$(record "$name")"
done
