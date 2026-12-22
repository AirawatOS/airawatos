#!/usr/bin/env bash
# P1 isolation check (protocol 8). Runs ON the staging host; read-only SQL. Before P1 and weekly.
#
#   tools/isolation_check.sh --init     record the baseline (max seq, kmc case/task/inbox and subscription counts)
#   tools/isolation_check.sh            compare with the baseline; exit 1 on any violation
#
# Reports: registry writes by any agent containing 'p1' since the baseline (must be 0); kmc platform.case /
# platform.task / platform.inbox_item live-count deltas and new ones mentioning p1/air outputs; platform.subscription
# count (must be unchanged); docker inspect of the last runner container (NetworkMode none, ReadonlyRootfs true,
# User 10001); peak memory of the last run.
set -euo pipefail
P1_HOME="${P1_HOME:-/data/p1-ops}"; OPS="$P1_HOME/ops"; mkdir -p "$OPS"
PG_CONTAINER="${PG_CONTAINER:-airawat-postgres}"; PG_USER="${PG_USER:-kernel}"; PG_DB="${PG_DB:-kernel}"; TENANT="${TENANT:-kmc}"
BASE="$OPS/isolation_baseline.env"
q() {  # read-only scalar query
  { echo "BEGIN READ ONLY; SET LOCAL statement_timeout = '60s';"; echo "$1"; echo "COMMIT;"; } |
    docker exec -i "$PG_CONTAINER" psql -U "$PG_USER" -d "$PG_DB" -X -q -A -t -v ON_ERROR_STOP=1 | tr -d '[:space:]'
}
live_count() {
  q "SELECT count(*) FROM registry_version WHERE (object #>> '{schema}') = '$1' AND id LIKE 'ds:$TENANT:%' AND tx_to IS NULL AND NOT retracted;"
}
NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

if [[ "${1:-}" == "--init" ]]; then
  {
    echo "BASE_AT=$NOW"
    echo "BASE_SEQ=$(q 'SELECT coalesce(max(seq),0) FROM registry_version;')"
    for s in platform.case platform.task platform.inbox_item platform.subscription; do
      echo "BASE_$(echo "$s" | tr '.a-z' '_A-Z')=$(live_count "$s")"
    done
  } > "$BASE"
  cat "$BASE"; exit 0
fi
[[ -s "$BASE" ]] || { echo "no baseline: run --init first" >&2; exit 2; }
# shellcheck disable=SC1090
. "$BASE"
fail=0; out=()
add() { out+=("$1"); echo "$1"; }

# 1. registry writes by any agent containing 'p1' since the baseline (seq range = primary-key index)
p1w="$(q "SELECT count(*) FROM registry_version WHERE seq > $BASE_SEQ AND agent ILIKE '%p1%';")"
add "p1_agent_registry_writes_since_baseline=$p1w (must be 0)"; [[ "$p1w" == "0" ]] || fail=1

# 2. kmc case / task / inbox_item: live-count deltas, and new ones that mention P1 or air outputs
for s in platform.case platform.task platform.inbox_item; do
  v="BASE_$(echo "$s" | tr '.a-z' '_A-Z')"; now="$(live_count "$s")"
  attr="$(q "SELECT count(*) FROM registry_version WHERE seq > $BASE_SEQ AND (object #>> '{schema}') = '$s' AND id LIKE 'ds:$TENANT:%' AND (object::text ILIKE '%p1%' OR object::text ILIKE '%air.sensor%' OR object::text ILIKE '%air_intelligence%');")"
  add "${s}_live=$now baseline=${!v} delta=$(( now - ${!v} )) new_attributable_to_p1_or_air=$attr (must be 0)"
  [[ "$attr" == "0" ]] || fail=1
done

# 3. automation subscriptions (kmc): must be unchanged
sub="$(live_count platform.subscription)"
add "platform.subscription_live=$sub baseline=$BASE_PLATFORM_SUBSCRIPTION (must be equal)"; [[ "$sub" == "$BASE_PLATFORM_SUBSCRIPTION" ]] || fail=1

# 4. the last runner container's isolation settings (captured by p1-hourly.sh while it ran)
if [[ -s "$OPS/last_inspect.txt" ]]; then
  ins="$(cat "$OPS/last_inspect.txt")"; add "last_container: $ins"
  [[ "$ins" == *"NetworkMode=none"* ]] || { add "VIOLATION: NetworkMode is not none"; fail=1; }
  [[ "$ins" == *"ReadonlyRootfs=true"* ]] || { add "VIOLATION: root filesystem is not read-only"; fail=1; }
  [[ "$ins" == *"User=10001"* ]] || { add "VIOLATION: container user is not 10001"; fail=1; }
else
  add "last_container: no inspect record yet"; fail=1
fi

# 5. peak memory of the last run
[[ -s "$OPS/last_run.json" ]] && add "last_run: $(cat "$OPS/last_run.json")"
[[ -s "$OPS/runs.ndjson" ]] && add "peak_memory_mib_max_over_all_runs=$(sed -E 's/.*"peak_memory_mib":([0-9]+).*/\1/' "$OPS/runs.ndjson" | sort -n | tail -1)"

status=$([[ $fail -eq 0 ]] && echo PASS || echo FAIL)
add "isolation_check $status at $NOW (baseline $BASE_AT, seq>$BASE_SEQ)"
printf '%s\n' "${out[@]}" > "$OPS/isolation_$(date -u +%Y%m%dT%H%M%SZ).txt"
exit $fail
