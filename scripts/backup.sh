#!/usr/bin/env bash
# Dumps the FeedForm database to a compressed file and removes dumps older than KEEP_DAYS.
# Run on the server: bash scripts/backup.sh      (BACKUP_DIR and KEEP_DAYS may be set)
set -euo pipefail
umask 077  # the dump holds password hashes: owner-only
cd "$(dirname "$0")/.."
dir="${BACKUP_DIR:-$HOME/backups/feedform}"
mkdir -p "$dir"
file="$dir/feedform-$(date +%F-%H%M%S).dump"
trap 'rm -f "$file.partial"' EXIT
docker compose exec -T db pg_dump -U feedform -Fc feedform > "$file.partial"
docker compose exec -T db pg_restore --list < "$file.partial" > /dev/null  # refuse an unreadable dump
mv "$file.partial" "$file"
find "$dir" -name 'feedform-*.dump' -mtime +"${KEEP_DAYS:-14}" -delete
echo "Saved $file ($(du -h "$file" | cut -f1))"
