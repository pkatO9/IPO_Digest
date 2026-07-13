#!/usr/bin/env bash
# Nightly Postgres backups: pg_dump of both databases (n8n, ipodigest),
# gzipped into $BACKUP_DIR, keeping the last $RETENTION_DAYS days.
# Run from cron as the deploy user (see DEPLOY.md for the crontab line
# and restore procedure). Requires the stack to be running.
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
COMPOSE_DIR=$(cd "$SCRIPT_DIR/.." && pwd)
BACKUP_DIR=${BACKUP_DIR:-$HOME/backups/ipodigest}
RETENTION_DAYS=${RETENTION_DAYS:-7}

mkdir -p "$BACKUP_DIR"
cd "$COMPOSE_DIR"
stamp=$(date +%F)

for db in n8n ipodigest; do
    out="$BACKUP_DIR/${db}_${stamp}.sql.gz"
    # POSTGRES_USER is read from the container's own environment
    docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" '"$db" \
        | gzip > "$out.tmp"
    if [[ ! -s "$out.tmp" ]]; then
        rm -f "$out.tmp"
        echo "ERROR: dump of '$db' produced no data" >&2
        exit 1
    fi
    mv "$out.tmp" "$out"
    echo "backed up $db -> $out ($(du -h "$out" | cut -f1))"
done

find "$BACKUP_DIR" -name '*.sql.gz' -mtime +"$RETENTION_DAYS" -delete
find "$BACKUP_DIR" -name '*.tmp' -mtime +1 -delete

echo "retained backups:"
ls -lh "$BACKUP_DIR"/*.sql.gz
