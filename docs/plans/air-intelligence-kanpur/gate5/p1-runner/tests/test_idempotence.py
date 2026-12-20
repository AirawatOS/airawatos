"""Idempotence and restart: re-runs never duplicate lines; state survives restarts; a crash mid-write is recovered."""
import json
import os
import shutil

import pandas as pd
import pytest

from conftest import ROOT


def lines(out):
    from p1runner import ledger as L
    return L.read_all(os.path.join(out, "predictions"))


def run(stream, ind, out, now):
    import replay
    from p1runner.runner import Runner
    replay.write_inputs(str(ind), *stream, pd.Timestamp(now))
    return Runner(str(ind), str(out)).run()


@pytest.fixture()
def env(monkeypatch):
    monkeypatch.setenv("P1_START_HOUR", "2026-10-20T00:00Z")
    monkeypatch.setenv("P1_PROTOCOL_COMMIT", "test")


def test_rerun_same_hour_writes_nothing(stream, tmp_path, env):
    out = tmp_path / "out"
    s1 = run(stream, tmp_path / "in", out, "2026-10-20T00:30Z")
    n1 = len(lines(out)); assert s1["lines_written"] == n1 == 30
    e1 = open(out / "eligibility" / "2026-10-20.ndjson").read()
    s2 = run(stream, tmp_path / "in", out, "2026-10-20T00:30Z")
    assert s2["lines_written"] == 0 and len(lines(out)) == n1
    assert open(out / "eligibility" / "2026-10-20.ndjson").read() == e1      # daily assessment not duplicated
    s3 = run(stream, tmp_path / "in", out, "2026-10-20T01:30Z")
    assert s3["lines_written"] == 30
    keys = [(r["target_hour"], r["station"], r["model"], r["instance"]) for r in lines(out)]
    assert len(keys) == len(set(keys))


def test_restart_equals_continuous_and_lost_state(stream, tmp_path, env):
    hours = ["2026-10-20T00:30Z", "2026-10-20T01:30Z", "2026-10-20T02:30Z", "2026-10-20T03:30Z"]
    a, b = tmp_path / "a", tmp_path / "b"
    for h in hours:
        run(stream, tmp_path / "ina", a, h)
    for h in hours[:2]:
        run(stream, tmp_path / "inb", b, h)
    # restart with lost runtime state (state/ wiped): the ledger alone prevents duplicates
    shutil.rmtree(b / "state")
    run(stream, tmp_path / "inb", b, hours[1])
    for h in hours[2:]:
        run(stream, tmp_path / "inb", b, h)
    key = lambda r: (r["target_hour"], r["station"], r["model"])
    A = {key(r): r["y_pred"] for r in lines(a)}; B = {key(r): r["y_pred"] for r in lines(b)}
    assert len(lines(b)) == len(B)                       # no duplicates
    assert A.keys() == B.keys()
    assert all(A[k] == B[k] for k in A)                 # same inputs as-of -> same predictions after a restart
    from p1runner import ledger as L
    assert L.verify(str(b / "predictions"))[0]


def test_missed_runs_catch_up_and_partial_line_recovered(stream, tmp_path, env):
    out = tmp_path / "out"
    run(stream, tmp_path / "in", out, "2026-10-20T00:30Z")
    p = out / "predictions" / "2026-10-20.ndjson"
    with open(p, "a") as fh:
        fh.write('{"partial": tr')                      # crash mid-write
    s = run(stream, tmp_path / "in", out, "2026-10-20T04:30Z")   # 3 missed runs
    assert s["lines_written"] == 4 * 30                 # 01:00..04:00 caught up; 00:00 not repeated
    from p1runner import ledger as L
    assert L.verify(str(out / "predictions"))[0]
    assert any(f.startswith("2026-10-20.ndjson.partial") for f in os.listdir(out / "predictions"))
    late = [r for r in lines(out) if r["target_hour"] == "2026-10-20T01:00:00Z"]
    assert late and all(r["truth_known_at_prediction"] for r in late)    # its truth was already stored: excluded from primary
