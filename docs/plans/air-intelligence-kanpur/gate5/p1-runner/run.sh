#!/bin/sh
# P1 runner entrypoint. One invocation = one hourly run.
#   IN_DIR  (default /in,  mounted read-only): readings.csv, cams.csv, now.txt   (extracted by the operator)
#   OUT_DIR (default /out, read-write):        predictions/ eligibility/ faults/ state/ runs/
#   P1_PROTOCOL_COMMIT: the frozen protocol commit (written into every line)
#   P1_START_HOUR (first run only): first target hour to predict, e.g. 2026-12-21T00:00Z
set -eu
IN_DIR="${IN_DIR:-/in}"
OUT_DIR="${OUT_DIR:-/out}"
[ -n "${P1_PROTOCOL_COMMIT:-}" ] || { echo "P1_PROTOCOL_COMMIT is not set: refusing to run" >&2; exit 2; }
for f in readings.csv cams.csv now.txt; do
  [ -r "$IN_DIR/$f" ] || { echo "missing $IN_DIR/$f" >&2; exit 2; }
done
cd /app
# -B: no .pyc writes; -E -s: ignore PYTHON* env vars and the user site; the package is in the read-only cwd /app
exec python -B -E -s -W ignore -m p1runner.runner --in "$IN_DIR" --out "$OUT_DIR"
