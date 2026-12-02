#!/bin/sh
# Restore check (S15-QA-08): dump the development database, restore the dump into a scratch
# database and compare the row count of every table of the catalog, imports and accounts apps,
# plus the applied migrations. The scratch database is dropped afterwards. Runs in the backup
# service:
#
#   docker compose run --rm --entrypoint sh backup /scripts/restore_check.sh
set -eu

scratch="${PGDATABASE}_restore_check"
work="$(mktemp -d)"
dump="$work/check.dump"
failures=0

counts() {
    # One line per table: name and row count, in name order.
    psql -tA -d "$1" -c "SELECT table_name FROM information_schema.tables
        WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
        AND (table_name LIKE 'catalog\_%' OR table_name LIKE 'imports\_%'
             OR table_name LIKE 'accounts\_%')
        ORDER BY table_name" |
        while read -r table; do
            echo "$table $(psql -tA -d "$1" -c "SELECT count(*) FROM \"$table\"")"
        done
}

pg_dump --format=custom --file="$dump"
counts "$PGDATABASE" >"$work/source.txt"
psql -tA -d "$PGDATABASE" -c "SELECT app || '.' || name FROM django_migrations ORDER BY 1" \
    >"$work/source-migrations.txt"

dropdb --if-exists --force --maintenance-db=postgres "$scratch"
createdb --maintenance-db=postgres "$scratch"
pg_restore --no-owner --dbname="$scratch" --exit-on-error "$dump"
counts "$scratch" >"$work/restored.txt"
psql -tA -d "$scratch" -c "SELECT app || '.' || name FROM django_migrations ORDER BY 1" \
    >"$work/restored-migrations.txt"

tables="$(wc -l <"$work/source.txt")"
if diff "$work/source.txt" "$work/restored.txt" >/dev/null; then
    echo "ok    $tables tables have the same row counts"
else
    echo "FAIL  row counts differ:"
    diff "$work/source.txt" "$work/restored.txt" || true
    failures=$((failures + 1))
fi
if diff "$work/source-migrations.txt" "$work/restored-migrations.txt" >/dev/null; then
    echo "ok    $(wc -l <"$work/source-migrations.txt") migrations applied in both"
else
    echo "FAIL  applied migrations differ"
    failures=$((failures + 1))
fi
grep -E '^catalog_(link|rack|change|historicallink) ' "$work/restored.txt" | sed 's/^/      /'

dropdb --force --maintenance-db=postgres "$scratch"
echo "ok    scratch database $scratch dropped"
rm -rf "$work"
if [ "$failures" -ne 0 ]; then
    echo "Restore check failed: $failures problem(s)."
    exit 1
fi
echo "Restore check passed."
