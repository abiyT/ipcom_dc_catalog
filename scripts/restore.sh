#!/bin/sh
# Restore a backup into this stack's database (S15). Runs in the backup service; stop the app
# first and start it again afterwards (docs/runbook.md, "Restore"):
#
#   docker compose -f compose.yaml stop app nginx
#   docker compose -f compose.yaml run --rm --entrypoint sh backup \
#       /scripts/restore.sh /backups/dccatalog-YYYY-MM-DD-HHMM.dump
#   docker compose -f compose.yaml up -d
#
# "latest" instead of a file name restores the newest dump in /backups.
# The database is dropped and created again, so everything in it is replaced by the dump.
set -eu

dump="${1:-}"
if [ "$dump" = "latest" ]; then
    dump="$(ls -1t /backups/dccatalog-*.dump 2>/dev/null | head -n 1)"
fi
if [ -z "$dump" ] || [ ! -f "$dump" ]; then
    echo "Usage: restore.sh /backups/dccatalog-YYYY-MM-DD-HHMM.dump (file not found: $dump)"
    exit 2
fi
pg_restore --list "$dump" >/dev/null
echo "Restoring $dump into database $PGDATABASE on $PGHOST ..."
dropdb --if-exists --force --maintenance-db=postgres "$PGDATABASE"
createdb --maintenance-db=postgres --owner="$PGUSER" "$PGDATABASE"
pg_restore --no-owner --role="$PGUSER" --dbname="$PGDATABASE" --exit-on-error "$dump"
links="$(psql -tA -c 'SELECT count(*) FROM catalog_link')"
racks="$(psql -tA -c 'SELECT count(*) FROM catalog_rack')"
changes="$(psql -tA -c 'SELECT count(*) FROM catalog_change')"
echo "Restored: $racks racks, $links links, $changes changes."
echo "Start the app again: docker compose -f compose.yaml up -d"
