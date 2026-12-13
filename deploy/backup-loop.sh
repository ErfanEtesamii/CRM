#!/bin/sh
# Runs backup.sh every day at 23:30 UTC (03:00 Tehran). A failure is logged and retried the next hour.
set -u
while true; do
  now=$(date -u +%s); target=$(date -u -d "today 23:30" +%s 2>/dev/null || echo $((now + 3600)))
  [ "$target" -le "$now" ] && target=$((target + 86400))
  sleep $((target - now))
  until sh /scripts/backup.sh; do echo "backup FAILED, retrying in 1 hour" >&2; sleep 3600; done
done
