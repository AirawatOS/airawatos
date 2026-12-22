"""P1 condition C3 (2026-12-22): extract.sh's CAMS city value uses only the latest version per (cell, hour) stored at or
before the cut, over the fixed cell list. Offline, against the fake `docker exec psql` in tests/fake_bin."""
import datetime as dt
import os
import subprocess

import pandas as pd

from conftest import ROOT

TOOLS = os.path.join(ROOT, "tools")
A, B = "893d8c00363ffff", "893d8c00b6bffff"          # in the fixed list
X = "893d8c7261bffff"                                 # a back-fill-only cell, not in the list


def z(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def test_cams_latest_version_fixed_cells(tmp_path):
    h = pd.Timestamp(dt.datetime.now(dt.timezone.utc)).floor("h") - pd.Timedelta(hours=3)
    h2 = h + pd.Timedelta(hours=1)
    sid = lambda c, t: f"ds:kmc:cell/cams/series/{c}/{t:%Y%m%d%H}"
    rows = [
        # hour h: A stored twice (forecast, then re-issue), B once, X (not in the list) once
        (100, sid(A, h), z(h), 100.0, z(h - pd.Timedelta(hours=5))),
        (101, sid(B, h), z(h), 120.0, z(h + pd.Timedelta(minutes=11))),
        (102, sid(X, h), z(h), 10.0, z(h - pd.Timedelta(hours=5))),
        (103, sid(A, h), z(h), 140.0, z(h + pd.Timedelta(minutes=11))),
        # hour h2: a single version per cell (must equal the plain mean)
        (104, sid(A, h2), z(h2), 50.0, z(h2 + pd.Timedelta(minutes=11))),
        (105, sid(B, h2), z(h2), 70.0, z(h2 + pd.Timedelta(minutes=11))),
        # a version stored after the cut must be ignored
        (106, sid(B, h2), z(h2), 999.0, z(h2 + pd.Timedelta(days=1))),
    ]
    fx = tmp_path / "pg"; fx.mkdir()
    pd.DataFrame(rows).to_csv(fx / "cams.csv", header=False, index=False)
    (fx / "readings.csv").write_text("")
    env = dict(os.environ, PATH=os.path.join(ROOT, "tests", "fake_bin") + os.pathsep + os.environ["PATH"],
               FAKE_PG_DIR=str(fx), FAKE_PG_LOG=str(tmp_path / "sql.log"), P1_HOME=str(tmp_path / "ops"))
    p = subprocess.run(["bash", os.path.join(TOOLS, "extract.sh"), str(tmp_path / "in")], env=env,
                       capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr
    c = pd.read_csv(tmp_path / "in" / "cams.csv").set_index("hour")
    assert abs(c.loc[z(h), "pm25"] - 130.0) < 1e-6           # latest A (140) and B (120); not 100, not X
    assert c.loc[z(h), "stored_at"] == z(h + pd.Timedelta(minutes=11))
    assert abs(c.loc[z(h2), "pm25"] - 60.0) < 1e-6           # single versions: plain mean; 999 stored after the cut
    assert len(c) == 2
