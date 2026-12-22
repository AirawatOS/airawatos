"""ISOLATION (protocol 8): no networking modules, writes only under OUT_DIR, tamper-evident prediction log."""
import ast
import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import ROOT, WORK

FORBIDDEN = {"socket", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "poplib", "imaplib",
             "telnetlib", "ssl", "asyncio", "xmlrpc", "websocket", "websockets", "subprocess", "multiprocessing", "ctypes"}
PKG_FILES = [os.path.join(ROOT, "p1runner", f) for f in sorted(os.listdir(os.path.join(ROOT, "p1runner"))) if f.endswith(".py")] + [os.path.join(ROOT, "score.py")]


def imports_of(path):
    tree = ast.parse(open(path).read())
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            mods.add(n.module.split(".")[0])
        elif isinstance(n, ast.Call) and getattr(n.func, "id", None) == "__import__":
            mods.add("__dynamic_import__")
    return mods


@pytest.mark.parametrize("path", PKG_FILES, ids=os.path.basename)
def test_no_networking_imports(path):
    bad = imports_of(path) & (FORBIDDEN | {"__dynamic_import__"})
    assert not bad, f"{os.path.basename(path)} imports {bad}"


def test_only_numpy_pandas_third_party():
    std = set(sys.stdlib_module_names)
    third = set()
    for p in PKG_FILES:
        third |= {m for m in imports_of(p) if m not in std and m != "p1runner"}
    assert third <= {"numpy", "pandas"}, third


def test_runtime_writes_only_under_out_and_no_sockets(stream, tmp_path):
    import replay
    import pandas as pd
    R, C = stream
    ind, out = tmp_path / "in", tmp_path / "out"
    replay.write_inputs(str(ind), R, C, pd.Timestamp("2026-10-20T00:30Z"))
    os.chmod(ind, 0o555)                       # inputs read-only, as mounted :ro in the container
    ev = tmp_path / "events.json"
    env = dict(os.environ, P1_START_HOUR="2026-10-19T22:00Z")
    r = subprocess.run([sys.executable, "-I", "-W", "ignore", os.path.join(ROOT, "tests", "_audit_run.py"), str(ind), str(out), str(ev)],
                       capture_output=True, text=True, env=env, timeout=600)
    assert r.returncode == 0, r.stderr[-3000:]
    events = json.load(open(ev))
    outp = os.path.realpath(str(out))
    writes = [p for k, p in events if k == "write"]
    assert writes, "expected the runner to write predictions"
    stray = [p for p in writes if not os.path.realpath(p).startswith(outp + os.sep) and os.path.realpath(p) != outp]
    assert not stray, f"writes outside OUT_DIR: {stray[:5]}"
    assert not [e for k, e in events if k == "net_or_proc"], "network or process events seen"
    os.chmod(ind, 0o755)


def _make_ledger(tmp_path):
    from p1runner import ledger as L
    d = tmp_path / "pred"
    lg = L.Ledger(str(d), lambda r: r["k"])
    lg.append("2026-12-21.ndjson", [{"k": i, "y_pred": 10.0 + i} for i in range(5)])
    lg.append("2026-12-22.ndjson", [{"k": 10 + i, "y_pred": 20.0 + i} for i in range(5)])
    return L, d


def test_hash_chain_detects_edited_line(tmp_path):
    L, d = _make_ledger(tmp_path)
    assert L.verify(str(d))[0]
    p = d / "2026-12-21.ndjson"
    lines = p.read_text().splitlines()
    rec = json.loads(lines[2]); rec["y_pred"] = 99.0
    lines[2] = L.canonical(rec)
    p.write_text("\n".join(lines) + "\n")
    ok, n, why = L.verify(str(d))
    assert not ok and "2026-12-21.ndjson:3" in why
    with pytest.raises(RuntimeError):
        L.Ledger(str(d), lambda r: r["k"])          # the runner refuses to append to a tampered log


def test_hash_chain_detects_deleted_line_and_recomputed_hash(tmp_path):
    L, d = _make_ledger(tmp_path)
    p = d / "2026-12-22.ndjson"
    lines = p.read_text().splitlines()
    p.write_text("\n".join(lines[:1] + lines[2:]) + "\n")
    assert not L.verify(str(d))[0]
    # an attacker who recomputes the edited line's own hash still breaks the next line's prev link
    L, d2 = _make_ledger(tmp_path / "b")
    p = d2 / "2026-12-21.ndjson"
    lines = p.read_text().splitlines()
    rec = json.loads(lines[1]); rec["y_pred"] = 1.0; rec["chain"] = L.chain_of(rec["prev"], rec)
    lines[1] = L.canonical(rec); p.write_text("\n".join(lines) + "\n")
    ok, _, why = L.verify(str(d2))
    assert not ok and ":3" in why
