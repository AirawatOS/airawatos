#!/usr/bin/env bash
# OnFailure handler: logs to the journal and calls P1_ALERT_CMD (host-side; the runner itself has no network).
UNIT="${1:-p1-runner.service}"
MSG="P1 runner FAILED: $UNIT at $(date -u +%Y-%m-%dT%H:%M:%SZ); see journalctl -u $UNIT and /data/p1-ops/ops/last_run.err"
logger -p user.err -t p1-runner "$MSG"
if [[ -n "${P1_ALERT_CMD:-}" ]]; then echo "$MSG" | sh -c "$P1_ALERT_CMD" || logger -p user.err -t p1-runner "alert command failed"; fi
