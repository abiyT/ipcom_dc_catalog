#!/bin/sh
# Backup check (S15-QA-07): run the backup once against the development database, with
# temporary folders, and check the result and the 30-day pruning. Runs in the backup service:
#
#   docker compose run --rm --entrypoint sh backup /scripts/backup_check.sh
set -u

work="$(mktemp -d)"
export BACKUP_DIR="$work/local"
export BACKUP_OFFSITE="$work/offsite"
mkdir -p "$BACKUP_DIR" "$BACKUP_OFFSITE"
touch "$BACKUP_OFFSITE/.dccatalog-offsite"
failures=0

check() {
    if [ "$1" -eq 0 ]; then
        echo "ok    $2"
    else
        echo "FAIL  $2"
        failures=$((failures + 1))
    fi
}

for folder in "$BACKUP_DIR" "$BACKUP_OFFSITE"; do
    touch -d "31 days ago" "$folder/dccatalog-old-31.dump"
    touch -d "29 days ago" "$folder/dccatalog-old-29.dump"
done

log="$work/log.txt"
if sh /backup.sh now >"$log" 2>&1; then rc=0; else rc=$?; fi
check "$rc" "backup ran in \"now\" mode"
cat "$log"

for folder in "$BACKUP_DIR" "$BACKUP_OFFSITE"; do
    made="$(find "$folder" -maxdepth 1 -name 'dccatalog-[0-9][0-9][0-9][0-9]-*.dump' | head -n 1)"
    [ -n "$made" ]
    check $? "one new dump in $folder"
    if [ -n "$made" ]; then
        echo "$(basename "$made")" | grep -Eq '^dccatalog-[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]{4}\.dump$'
        check $? "name dccatalog-YYYY-MM-DD-HHMM.dump ($(basename "$made"))"
        pg_restore --list "$made" >/dev/null
        check $? "pg_restore can read it"
    fi
    [ ! -e "$folder/dccatalog-old-31.dump" ]
    check $? "a dump 31 days old was pruned from $folder"
    [ -e "$folder/dccatalog-old-29.dump" ]
    check $? "a dump 29 days old was kept in $folder"
done
grep -q "wrote " "$log"
check $? "the log names the dump and its size"
grep -q "copied to " "$log"
check $? "the log names the copy"
grep -q "pruned .*dccatalog-old-31.dump" "$log"
check $? "the log names the pruned files"

rm -rf "$work"
if [ "$failures" -ne 0 ]; then
    echo "Backup check failed: $failures problem(s)."
    exit 1
fi
echo "Backup check passed."
