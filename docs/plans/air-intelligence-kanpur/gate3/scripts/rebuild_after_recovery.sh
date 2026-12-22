#!/bin/bash
# Rebuild everything on a fresh registry export as a VERSIONED snapshot, rerun all experiments, compare with the
# pre-recovery snapshot. Usage: bash rebuild_after_recovery.sh <snapshot-label>   (e.g. v2-post-recovery-20261220)
set -euo pipefail
T=/Users/manishsv/.claude/jobs/8ad4875a/tmp; L="$1"; SRC=$T/aq-src-$L; OUT=$T/aq-snap-$L; PY=$T/aq-venv/bin/python
mkdir -p "$SRC" "$OUT"
cp $T/aq-audit/space_aoi.jsonl $T/aq-audit/research_*.pkl "$SRC/"
ssh -o ConnectTimeout=40 airos 'mkdir -p /tmp/aqx && for spec in "air.sensor_reading|ds:kmc:air/sensor_reading/|ds:kmc:air/sensor_reading0" "cell.boundary_layer|ds:kmc:|ds:kmc;" "cell.cams|ds:kmc:|ds:kmc;" "signal.fire|ds:kmc:signal/fire/|ds:kmc:signal/fire0" "geo.ward|ds:kmc:|ds:kmc;"; do s=${spec%%|*}; r=${spec#*|}; lo=${r%%|*}; hi=${r#*|}; docker exec airawat-postgres psql -U kernel -d kernel -At -c "set statement_timeout=120000; copy (select jsonb_build_object('"'"'_id'"'"',id,'"'"'_tx_from'"'"',tx_from,'"'"'_version'"'"',version,'"'"'o'"'"',object) from registry_version where tx_to is null and retracted = false and (object #>> '"'"'{schema}'"'"')='"'"'$s'"'"' and id >= '"'"'$lo'"'"' and id < '"'"'$hi'"'"') to stdout" | grep "^{" | gzip > /tmp/aqx/$s.jsonl.gz; echo "$s $(zcat /tmp/aqx/$s.jsonl.gz | wc -l)"; done'
scp -q 'airos:/tmp/aqx/*.gz' "$SRC/"; ssh airos 'rm -rf /tmp/aqx'
$PY -W ignore $T/aq-scripts/aq_build.py "$SRC" "$OUT" --g3-res 8 | tail -3
$PY -W ignore $T/aq-scripts/test_aq_build.py "$OUT" 2>&1 | tail -1
$PY -W ignore $T/aq-scripts/aq_analyses.py "$OUT" "$SRC" "$OUT/analyses.json" > "$OUT/analyses.log" 2>&1 || tail -3 "$OUT/analyses.log"
$PY -W ignore $T/aq-scripts/calib_regional.py "$OUT" "$OUT/calib_regional.json" | tail -1
$PY -W ignore $T/aq-scripts/dyn_calib.py "$OUT" "$OUT/dyn_calib.json" > "$OUT/dyn_calib.log" 2>&1 || tail -3 "$OUT/dyn_calib.log"
# completeness vs research on the new export (needs readings.pkl in the audit layout)
$PY -W ignore -c "
import pandas as pd; q = pd.read_parquet('$OUT/qa_readings.parquet')
q = q.rename(columns={'sensor_id':'sensor','network':'origin','hour_utc':'ts'}); q.to_pickle('$SRC/readings.pkl')"
$PY -W ignore $T/aq-scripts/completeness.py "$SRC" "$OUT" > "$OUT/completeness.log" 2>&1 || true
( cd "$OUT" && shasum -a 256 *.parquet *.json > SHA256SUMS )
echo "snapshot $L → $OUT"
