#!/bin/sh
# Nightly database backup for the DC Catalog (S15). Runs in the `backup` service (postgres:17),
# which connects to the database with PGHOST, PGDATABASE, PGUSER and PGPASSWORD.
#
#   sh /backup.sh          wait for BACKUP_TIME every day, then back up (the service default)
#   sh /backup.sh now      back up once now, then stop
#
# Each backup is a pg_dump custom-format file dccatalog-YYYY-MM-DD-HHMM.dump in BACKUP_DIR,
# checked with pg_restore --list, then copied to BACKUP_OFFSITE (a network share mounted on the
# VM, marked by the file .dccatalog-offsite). Files older than BACKUP_KEEP_DAYS are removed from
# both folders. Every step writes one log line (docker compose logs backup).
set -eu

DIR="${BACKUP_DIR:-/backups}"
OFFSITE="${BACKUP_OFFSITE:-/offsite}"
KEEP="${BACKUP_KEEP_DAYS:-30}"
AT="${BACKUP_TIME:-02:30}"
MARKER=".dccatalog-offsite"

log() {
    echo "$(date '+%Y-%m-%d %H:%M:%S') backup: $*"
}

prune() {
    # Files at least KEEP whole days old go; younger ones stay.
    find "$1" -maxdepth 1 -type f -name 'dccatalog-*.dump' -mtime +"$((KEEP - 1))" | sort |
        while read -r old; do
            rm -f "$old" && log "pruned $old"
        done
}

backup_once() {
    mkdir -p "$DIR"
    stamp="$(date '+%Y-%m-%d-%H%M')"
    file="$DIR/dccatalog-$stamp.dump"
    part="$file.part"
    if ! pg_dump --format=custom --file="$part"; then
        rm -f "$part"
        log "FAILED: pg_dump could not dump database $PGDATABASE"
        return 1
    fi
    if ! pg_restore --list "$part" >/dev/null; then
        rm -f "$part"
        log "FAILED: the dump could not be read back"
        return 1
    fi
    mv "$part" "$file"
    log "wrote $file ($(du -h "$file" | cut -f1))"
    status=0
    if [ -f "$OFFSITE/$MARKER" ]; then
        if cp -p "$file" "$OFFSITE/"; then
            log "copied to $OFFSITE"
            prune "$OFFSITE"
        else
            log "FAILED: copy to $OFFSITE"
            status=1
        fi
    else
        log "WARNING: off-VM folder $OFFSITE is not mounted (no $MARKER file); copy skipped"
        status=1
    fi
    prune "$DIR"
    return "$status"
}

if [ "${1:-}" = "now" ]; then
    backup_once
    exit $?
fi

log "scheduled daily at $AT, keeping $KEEP days in $DIR and $OFFSITE"
while true; do
    now="$(date +%s)"
    next="$(date -d "today $AT" +%s)"
    if [ "$next" -le "$now" ]; then
        next="$(date -d "tomorrow $AT" +%s)"
    fi
    sleep "$((next - now))"
    backup_once || log "backup finished with problems; see the lines above"
done
