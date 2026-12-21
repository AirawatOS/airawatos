#!/usr/bin/env bash
# One P1 hour on the staging host: extract (read-only) -> isolated runner container. Called by p1-runner.service.
# Environment (from /etc/p1/p1.env): P1_HOME, P1_OUT (/data/p1), P1_IMAGE_TAG, P1_PROTOCOL_COMMIT, P1_START_HOUR,
#   P1_TOOLS (/opt/p1/tools), KEEP_IN_DIRS (48).
set -euo pipefail
umask 027
P1_HOME="${P1_HOME:-/data/p1-ops}"; P1_OUT="${P1_OUT:-/data/p1}"; P1_TOOLS="${P1_TOOLS:-/opt/p1/tools}"
: "${P1_IMAGE_TAG:?set P1_IMAGE_TAG}"; : "${P1_PROTOCOL_COMMIT:?set P1_PROTOCOL_COMMIT}"
KEEP_IN_DIRS="${KEEP_IN_DIRS:-48}"
OPS="$P1_HOME/ops"; mkdir -p "$OPS" "$P1_HOME/in" "$P1_OUT"

exec 9>"$P1_HOME/hourly.lock"
flock -n 9 || { echo "previous P1 hour still running; skipping" >&2; exit 0; }

TS="$(date -u +%Y%m%dT%H%M%SZ)"
IN="$P1_HOME/in/$TS"; mkdir -p "$IN"
"$P1_TOOLS/extract.sh" "$IN"
chmod -R a+rX "$IN"                                    # readable by the container user (mounted read-only)

NAME="p1-run-$TS"
# create → inspect → start: the isolation settings are recorded for EVERY run, however short (a sub-second run used
# to finish before the sampler looked, leaving an empty inspect line that the isolation check flagged)
docker create --rm --name "$NAME" \
  --network none --read-only --tmpfs /tmp:rw,size=64m \
  --memory 2g --memory-swap 2g --cpus 1 --pids-limit 256 \
  --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges \
  -e P1_PROTOCOL_COMMIT="$P1_PROTOCOL_COMMIT" -e P1_START_HOUR="${P1_START_HOUR:-}" \
  -v "$IN":/in:ro -v "$P1_OUT":/out \
  "p1-runner:$P1_IMAGE_TAG" > /dev/null
docker inspect "$NAME" > "$OPS/last_inspect.json"
docker inspect -f 'NetworkMode={{.HostConfig.NetworkMode}} ReadonlyRootfs={{.HostConfig.ReadonlyRootfs}} User={{.Config.User}} Memory={{.HostConfig.Memory}} NanoCpus={{.HostConfig.NanoCpus}} CapDrop={{.HostConfig.CapDrop}} Image={{.Config.Image}}' "$NAME" > "$OPS/last_inspect.txt"
docker start -a "$NAME" > "$OPS/last_run.out" 2> "$OPS/last_run.err" &
PID=$!

# while it runs: sample memory (peak = max over 1 s samples; a sub-second run may record 0)
peak=0
while kill -0 "$PID" 2>/dev/null; do
  m="$( { docker stats --no-stream --format '{{.MemUsage}}' "$NAME" 2>/dev/null || true; } | awk '{v=$1; u=v; gsub(/[0-9.]/,"",u); gsub(/[^0-9.]/,"",v); f=(u=="GiB")?1024:(u=="MiB")?1:(u=="KiB")?1/1024:(u=="B")?1/1048576:0; printf "%d", v*f}' || true)"
  [[ -n "$m" && "$m" -gt "$peak" ]] && peak="$m"
  sleep 1
done
rc=0; wait "$PID" || rc=$?
printf '{"ts":"%s","in":"%s","exit_code":%d,"peak_memory_mib":%d,"inspect":"%s"}\n' \
  "$TS" "$IN" "$rc" "$peak" "$(tr -d '"' < "$OPS/last_inspect.txt" 2>/dev/null)" | tee "$OPS/last_run.json" >> "$OPS/runs.ndjson"

# keep the last KEEP_IN_DIRS extraction folders (evidence for audits); the rolling store lives in extract/
ls -1d "$P1_HOME"/in/*/ 2>/dev/null | sort | head -n -"$KEEP_IN_DIRS" | xargs -r rm -rf
exit "$rc"
