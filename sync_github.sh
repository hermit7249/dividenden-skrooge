#!/usr/bin/env bash
set -e

if git diff --quiet && git diff --cached --quiet; then
  echo "Keine Änderungen zum Pushen vorhanden."
  exit 0
fi

MSG="${1:-Auto-Update $(date '+%Y-%m-%d %H:%M')}"
git add -A
git commit -m "$MSG"
git push origin master
