#!/usr/bin/env bash
# P1 input extraction. Runs ON the staging host. READ-ONLY against the registry.
#
#   tools/extract.sh <IN_DIR>
#
# Produces <IN_DIR>/readings.csv, cams.csv, now.txt for one runner invocation:
#   * now.txt is taken BEFORE any query (the data cut); rows stored later are dropped by the runner anyway.
#   * each run pulls only rows with seq above a cursor (minus a small overlap, deduplicated by seq locally, so a
#     transaction that committed late with a lower seq is still picked up), using index-friendly filters only:
#       (object #>> '{schema}') = '<schema>' AND id LIKE 'ds:kmc:...%' AND tx_to IS NULL AND NOT retracted AND seq > N
#     every statement runs in a READ ONLY transaction with statement_timeout 60 s;
#   * stored_at = tx_from (the registry's own availability time), normalised to UTC ISO-8601 Z;
#   * a rolling local store (EXTRACT_DIR) keeps 22 days of increments; readings.csv is its last 21 days.
# Environment: P1_HOME (/data/p1-ops), EXTRACT_DIR ($P1_HOME/extract), PG_CONTAINER (airawat-postgres),
#              PG_USER (kernel), PG_DB (kernel), TENANT (kmc), SEQ_OVERLAP (20000), BOOTSTRAP_TIMEOUT (300s),
#              CAMS_CELLS (fixed list of 25 sample cells; see below).
set -euo pipefail
umask 027
IN_DIR="${1:?usage: extract.sh <IN_DIR>}"
P1_HOME="${P1_HOME:-/data/p1-ops}"
EXTRACT_DIR="${EXTRACT_DIR:-$P1_HOME/extract}"
PG_CONTAINER="${PG_CONTAINER:-airawat-postgres}"
PG_USER="${PG_USER:-kernel}"; PG_DB="${PG_DB:-kernel}"
TENANT="${TENANT:-kmc}"
SEQ_OVERLAP="${SEQ_OVERLAP:-20000}"
BOOTSTRAP_TIMEOUT="${BOOTSTRAP_TIMEOUT:-300s}"
# Fixed CAMS sample-cell list (H3 res 9): the 25 cells of kmc's live cams-regional series (P1 condition C3, 2026-12-22).
CAMS_CELLS="${CAMS_CELLS:-893d8c00363ffff 893d8c00b6bffff 893d8c01ac7ffff 893d8c08acbffff 893d8c0ab7bffff 893d8c0c997ffff 893d8c0d4b7ffff 893d8c0dcafffff 893d8c0e253ffff 893d8c0ea5bffff 893d8c0eca7ffff 893d8c38423ffff 893d8c3918fffff 893d8c3b4afffff 893d8c704bbffff 893d8c70c07ffff 893d8c72527ffff 893d8c72997ffff 893d8c734b3ffff 893d8c7418bffff 893d8c7540fffff 893d8c75c73ffff 893d8c76433ffff 893d8c76c77ffff 893d8c77183ffff}"
WINDOW_DAYS=21; KEEP_DAYS=22
mkdir -p "$EXTRACT_DIR" "$IN_DIR"

NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ)"                                # data cut: BEFORE the queries
days_ago() { date -u -d "-$1 days" +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u -v-"$1"d +%Y-%m-%dT%H:%M:%SZ; }   # GNU or BSD date
CUT_KEEP="$(days_ago "$KEEP_DAYS")"
CUT_WIN="$(days_ago "$WINDOW_DAYS")"

pg() {   # pg <timeout> : SQL on stdin, CSV on stdout; read-only transaction
  { echo "BEGIN READ ONLY; SET LOCAL statement_timeout = '$1';"; cat; echo "COMMIT;"; } |
    docker exec -i "$PG_CONTAINER" psql -U "$PG_USER" -d "$PG_DB" -X -q -v ON_ERROR_STOP=1
}
utc() { echo "to_char(($1)::timestamptz AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"')"; }

pull() {   # pull <name> <schema> <id-prefix> <select-list>  -> appends "seq,<fields>" rows to $EXTRACT_DIR/<name>_store.csv
  local name="$1" schema="$2" prefix="$3" cols="$4" store="$EXTRACT_DIR/$1_store.csv" cur="$EXTRACT_DIR/$1.cursor"
  local c timeout extra
  if [[ -s "$cur" ]]; then
    c="$(cat "$cur")"; timeout="60s"; extra="AND seq > $(( c > SEQ_OVERLAP ? c - SEQ_OVERLAP : 0 ))"
  else  # first run: bounded by observation time instead (one longer statement)
    c=0; timeout="$BOOTSTRAP_TIMEOUT"; extra="AND (object->>'observed_at') >= '${CUT_KEEP:0:10}'"
  fi
  local tmp="$EXTRACT_DIR/.$name.inc"
  pg "$timeout" > "$tmp" <<SQL
COPY (
  SELECT seq, $cols
    FROM registry_version
   WHERE (object #>> '{schema}') = '$schema'
     AND id LIKE '$prefix%'
     AND tx_to IS NULL
     AND NOT retracted
     $extra
   ORDER BY seq
) TO STDOUT WITH (FORMAT csv);
SQL
  # merge: dedupe by seq (first column), keep rows observed within KEEP_DAYS
  touch "$store"
  awk -F, -v keep="$CUT_KEEP" -v obs_col="$5" '!seen[$1]++ && $obs_col >= keep' "$store" "$tmp" > "$store.new"
  mv "$store.new" "$store"
  local mx; mx="$(awk -F, 'BEGIN{m=0} {if ($1+0 > m) m=$1+0} END{print m}' "$tmp")"
  if [[ "$mx" -gt "$c" ]]; then echo "$mx" > "$cur.new" && mv "$cur.new" "$cur"; fi
  echo "extract $name: $(wc -l < "$tmp") rows pulled, store $(wc -l < "$store") rows, cursor $(cat "$cur" 2>/dev/null || echo 0)" >&2
  rm -f "$tmp"
}

# air.sensor_reading -> seq,sensor_id,origin,lat,lon,observed_at,pm25,stored_at   (observed_at = column 6)
pull readings air.sensor_reading "ds:$TENANT:" \
  "object->>'sensor_id',
   lower(coalesce(object->>'origin', object->>'source', object #>> '{prov,origin}', '')),
   coalesce(object #>> '{space,point,lat}', object #>> '{space,lat}', object #>> '{space,centroid,1}'),
   coalesce(object #>> '{space,point,lon}', object #>> '{space,lon}', object #>> '{space,centroid,0}'),
   $(utc "object->>'observed_at'"),
   object->>'pm25',
   $(utc tx_from)" 6

# cell.cams hourly series (one row per sample cell) -> seq,cell_id,hour,pm25,stored_at   (hour = column 3)
pull cams cell.cams "ds:$TENANT:cell/cams/series/" \
  "id, $(utc "object->>'observed_at'"), object->>'pm25', $(utc tx_from)" 3

# ---- IN_DIR files (written to temp names, then renamed) ----
{
  echo "sensor_id,origin,lat,lon,observed_at,pm25,stored_at"
  awk -F, -v w="$CUT_WIN" 'BEGIN{OFS=","} $6 >= w {print $2,$3,$4,$5,$6,$7,$8}' "$EXTRACT_DIR/readings_store.csv"
} > "$IN_DIR/.readings.csv" && mv "$IN_DIR/.readings.csv" "$IN_DIR/readings.csv"

# CAMS city value per hour (P1 condition C3, 2026-12-22): for each (cell, hour) of the FIXED cell list take only the
# LATEST version stored at or before the cut (newest stored_at, then highest seq), then average over cells.
# Superseded versions (a CAMS re-issue keeps the earlier rows in the store) are never mixed in; stored_at = when the
# last contributing (latest) cell version was stored.
{
  echo "hour,pm25,stored_at"
  awk -F, -v w="$CUT_WIN" -v now="$NOW" -v cells="$CAMS_CELLS" '
    BEGIN { nc = split(cells, c, " "); for (i = 1; i <= nc; i++) ok[c[i]] = 1 }
    $3 >= w && $4 != "" && $5 <= now {
      split($2, p, "/"); cell = p[4]; if (!(cell in ok)) next
      k = cell SUBSEP $3
      if (!(k in bs) || $5 > bs[k] || ($5 == bs[k] && $1 + 0 > bq[k])) { bs[k] = $5; bq[k] = $1 + 0; bv[k] = $4 }
    }
    END {
      for (k in bv) { split(k, a, SUBSEP); h = a[2]; s[h] += bv[k]; n[h]++; if (bs[k] > m[h]) m[h] = bs[k] }
      for (h in s) printf "%s,%.4f,%s\n", h, s[h] / n[h], m[h]
    }' "$EXTRACT_DIR/cams_store.csv" | sort
} > "$IN_DIR/.cams.csv" && mv "$IN_DIR/.cams.csv" "$IN_DIR/cams.csv"

echo "$NOW" > "$IN_DIR/.now.txt" && mv "$IN_DIR/.now.txt" "$IN_DIR/now.txt"
echo "extract done: now=$NOW in=$IN_DIR" >&2
