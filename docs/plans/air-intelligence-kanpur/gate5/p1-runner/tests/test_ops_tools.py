"""Staging tools, offline: extract.sh against a fake `docker exec psql` (fixture rows), the runner on its output,
and static checks that the SQL is read-only and index-friendly and the container flags are as required."""
import datetime as dt
import os
import re
import subprocess

import pandas as pd
import pytest

from conftest import ROOT

TOOLS = os.path.join(ROOT, "tools")


def fixtures(stream, d, shift_to):
    R, C = stream
    r = R[(R.observed_at >= "2026-11-27") & (R.observed_at < "2026-12-01")].copy()
    shift = shift_to - pd.Timestamp("2026-11-30T23:00Z")
    for c in ("observed_at", "stored_at"):
        r[c] = (r[c] + shift).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    r = r.reset_index(drop=True)
    r.insert(0, "seq", range(1000, 1000 + len(r)))
    r["origin"] = r.origin.map(lambda o: f"idss-{o}")           # the runner's alias map normalises origins
    cols = ["seq", "sensor_id", "origin", "lat", "lon", "observed_at", "pm25", "stored_at"]
    c = C[(C.hour >= "2026-11-27") & (C.hour < "2026-12-01")].copy()
    c["hour"] = c.hour + shift; c["stored_at"] = c.stored_at + shift
    rows = []
    for i, x in enumerate(c.itertuples()):                     # two sample cells per hour, mean = the city value
        for j, dv in enumerate((-5.0, 5.0)):
            rows.append((500000 + 2 * i + j, f"ds:kmc:cell/cams/series/cell{j}/{x.hour:%Y%m%d%H}", x.hour.strftime("%Y-%m-%dT%H:%M:%SZ"),
                         x.pm25 + dv, x.stored_at.strftime("%Y-%m-%dT%H:%M:%SZ")))
    cam = pd.DataFrame(rows)
    half = len(r) // 2
    r.iloc[:half][cols].to_csv(os.path.join(d, "readings.csv"), header=False, index=False)
    cam.to_csv(os.path.join(d, "cams.csv"), header=False, index=False)
    return r[cols], half


def test_extract_then_runner(stream, tmp_path):
    now = pd.Timestamp(dt.datetime.now(dt.timezone.utc)).floor("h") - pd.Timedelta(hours=1)
    fx = tmp_path / "pg"; fx.mkdir()
    r, half = fixtures(stream, str(fx), now)
    env = dict(os.environ, PATH=os.path.join(ROOT, "tests", "fake_bin") + os.pathsep + os.environ["PATH"],
               FAKE_PG_DIR=str(fx), FAKE_PG_LOG=str(tmp_path / "sql.log"), P1_HOME=str(tmp_path / "ops"))
    run = lambda d: subprocess.run(["bash", os.path.join(TOOLS, "extract.sh"), str(tmp_path / d)], env=env, capture_output=True, text=True, timeout=300)
    p = run("in1"); assert p.returncode == 0, p.stderr
    # second hour: the "registry" gained the rest of the rows; only rows above the cursor (minus overlap) come back
    r.to_csv(fx / "readings.csv", header=False, index=False)
    p = run("in2"); assert p.returncode == 0, p.stderr
    got = pd.read_csv(tmp_path / "in2" / "readings.csv")
    assert list(got.columns) == ["sensor_id", "origin", "lat", "lon", "observed_at", "pm25", "stored_at"]
    assert len(got) == len(r) and not got.duplicated().any()            # deduplicated across increments
    cams = pd.read_csv(tmp_path / "in2" / "cams.csv")
    assert list(cams.columns) == ["hour", "pm25", "stored_at"] and cams.hour.is_unique
    assert (tmp_path / "in2" / "now.txt").read_text().strip().endswith("Z")
    assert int((tmp_path / "ops" / "extract" / "readings.cursor").read_text()) == int(r.seq.max())
    sql = (tmp_path / "sql.log").read_text()
    for must in ("BEGIN READ ONLY", "statement_timeout = '60s'", "(object #>> '{schema}') = 'air.sensor_reading'",
                 "(object #>> '{schema}') = 'cell.cams'", "id LIKE 'ds:kmc:", "tx_to IS NULL", "NOT retracted", "AND seq > "):
        assert must in sql, must
    assert not re.search(r"\b(INSERT|UPDATE|DELETE|TRUNCATE|ALTER|CREATE|DROP|GRANT)\b", sql, re.I)
    # the runner accepts the extraction as its IN_DIR
    from p1runner.runner import Runner
    os.environ["P1_START_HOUR"] = (now - pd.Timedelta(hours=2)).strftime("%Y-%m-%dT%H:%MZ")
    try:
        s = Runner(str(tmp_path / "in2"), str(tmp_path / "out")).run()
    finally:
        del os.environ["P1_START_HOUR"]
    assert s["lines_written"] > 0 and s["estimate_lines_written"] > 0
    assert s["excluded_rows"]["atmos"] > 0                               # origin 'idss-atmos' normalised, then excluded


def test_ops_scripts_static():
    hourly = open(os.path.join(TOOLS, "p1-hourly.sh")).read()
    for flag in ("--network none", "--read-only", "--memory 2g", "--cpus 1", "--user 10001", ":/in:ro", ":/out", "--rm"):
        assert flag in hourly, flag
    iso = open(os.path.join(TOOLS, "isolation_check.sh")).read()
    assert "BEGIN READ ONLY" in iso and "statement_timeout = '60s'" in iso
    assert not re.search(r"\b(INSERT|UPDATE|DELETE|TRUNCATE|ALTER|DROP|GRANT)\b", iso)
    timer = open(os.path.join(TOOLS, "systemd", "p1-runner.timer")).read()
    assert "*:50:00" in timer
    assert "OnFailure=p1-alert@%n.service" in open(os.path.join(TOOLS, "systemd", "p1-runner.service")).read()
    for f in ("extract.sh", "p1-hourly.sh", "isolation_check.sh", "p1-alert.sh"):
        assert subprocess.run(["bash", "-n", os.path.join(TOOLS, f)]).returncode == 0, f
