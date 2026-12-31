#!/usr/bin/env bash
# Idempotent weekly-census cron install for THIS machine. vicar-mainframe runs
# at 04:00 Sunday (after the 03:00 NAS drive-inventory sync); every other host
# runs at 04:30 so the two report writers never collide in a census folder they share.
# The log goes to this machine's own disk, outside the clone, and the
# redirect covers both scripts so a collector failure is recorded too.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
MARK="# machine_census weekly"
LOG_DIR="$HOME/.local/state/vicarius/machine_census"
[[ "$(hostname)" == "vicar-mainframe" ]] && MIN_HR="0 4" || MIN_HR="30 4"
LINE="$MIN_HR * * 0 ( /usr/bin/python3 $HERE/collect.py --quiet && /usr/bin/python3 $HERE/report.py ) >> $LOG_DIR/census_cron.log 2>&1 $MARK"
mkdir -p "$LOG_DIR"
( crontab -l 2>/dev/null | grep -vF "$MARK"; echo "$LINE" ) | crontab -
echo "[machine_census] weekly cron installed on $(hostname): $(crontab -l | grep -F "$MARK")"
