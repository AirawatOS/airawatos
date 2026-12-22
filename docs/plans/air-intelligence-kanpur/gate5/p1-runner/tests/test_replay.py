"""REPLAY (1-30 Nov 2026, warm-up from 7 Oct; runs from 15 Oct): leakage, truth-after-prediction and leave-station-out
checks on the committed logs, plus the replay metrics (score.py). The replay itself is produced by tools/replay.py
(about 30 min); set P1_REPLAY_OUT to reuse an existing replay output."""
import json
import os

import numpy as np
import pandas as pd
import pytest

from conftest import ROOT, SNAP, WORK

OUT = os.environ.get("P1_REPLAY_OUT", os.path.join(WORK, "replay", "out"))
NOV = (pd.Timestamp("2026-11-01", tz="UTC"), pd.Timestamp("2026-12-01", tz="UTC"))


@pytest.fixture(scope="module")
def replay_out(stream):
    if not os.path.exists(os.path.join(OUT, "state", "state.json")):
        import replay
        replay.replay(SNAP, os.path.join(WORK, "replay"), OUT, "2026-10-15T00:30Z", "2026-11-30T23:30Z", "2026-10-15T00:00Z")
    return OUT


@pytest.fixture(scope="module")
def preds(replay_out):
    from p1runner import ledger as L
    return pd.DataFrame(L.read_all(os.path.join(replay_out, "predictions")))


@pytest.fixture(scope="module")
def nearest():
    s = pd.read_parquet(os.path.join(SNAP, "sensors.parquet"))
    return s.set_index("sensor_id").nearest_ref.map(lambda r: None if r is None else next((x for x in ("fti_kidwai_nagar", "nehru_nagar", "nsi_kalyanpur") if x in r), None))


def test_logs_intact(replay_out):
    from p1runner import ledger as L
    for d in ("predictions", "eligibility", "faults"):
        ok, n, why = L.verify(os.path.join(replay_out, d))
        assert ok and n > 0, (d, why)


def test_every_hour_predicted_once(preds, stream):
    P = preds[pd.to_datetime(preds.target_hour, utc=True).between(*NOV, inclusive="left")]
    k = P.groupby(["target_hour", "station", "model"]).size()
    assert k.max() == 1 and (k.groupby(level="target_hour").size() == 30).all()
    assert P.target_hour.nunique() == 720                      # AM-3: every CPCB label hour, low-cost or not
    # low-cost models: a value only where low-cost hour H-1 exists; in ingestion gaps a null line with the reason
    R, _ = stream
    lc = R[R.origin.isin(["airveda", "aurassure"]) & R.pm25.notna()].observed_at + pd.Timedelta(hours=1)
    have = {h.strftime("%Y-%m-%dT%H:%M:%SZ") for h in lc if NOV[0] <= h < NOV[1]}
    gap = P[~P.target_hour.isin(have) & P.model.isin(["M3", "M4", "M5", "M6", "M7", "M8"])]
    assert len(gap) and gap.y_pred.isna().all() and gap.null_reason.str.contains("not stored at issuance").all()
    assert (~gap.inputs_present).all()
    base = P[~P.target_hour.isin(have) & P.model.isin(["M0", "M1"])]
    assert base.y_pred.notna().mean() > 0.9                    # CPCB baselines keep predicting through low-cost outages
    # (CAMS was missing in most of the same snapshot gaps, so M2/M2c null there with their own reason)


def test_fallback_estimate_E(replay_out, preds):
    from p1runner import ledger as L
    E = pd.DataFrame(L.read_all(os.path.join(replay_out, "estimates")))
    En = E[pd.to_datetime(E.target_hour, utc=True).between(*NOV, inclusive="left")]
    assert En.groupby(["target_hour", "station"]).size().max() == 1 and len(En) == 720 * 3
    assert "E" not in set(preds.model)                         # never mixed into the model lines
    P = preds.set_index(["target_hour", "station", "model"])
    order = ["M8", "M7", "M1", "M2c", "M0"]
    for _, e in En.iterrows():
        if e.method is None:
            continue
        src = P.loc[(e.target_hour, e.station, e.method)]
        assert src.y_pred == e.y_pred and src.predicted_at == e.predicted_at
        for higher in order[:order.index(e.method)]:          # every higher level was unavailable, with a reason
            assert higher in e.higher_levels_unavailable
        assert e.validity_limits
        if e.method == "M0":
            assert pd.Timestamp(e.target_hour) - pd.Timestamp(src.inputs["cpcb_label"]) <= pd.Timedelta(hours=3)
    assert set(En.method.dropna()) >= {"M8", "M1"}


def test_no_input_stored_after_predicted_at(preds, stream):
    R, C = stream
    pa = pd.to_datetime(preds.predicted_at, utc=True)
    st = pd.to_datetime(preds.inputs_max_stored_at, utc=True)
    assert (st.isna() | (st <= pa)).all()
    # independent: every low-cost hour used is stored (observed + 1h25) by predicted_at; CPCB labels used < target
    lc = preds.inputs.map(lambda i: i.get("lc_hour"))
    m = lc.notna()
    assert (pd.to_datetime(lc[m], utc=True) + pd.Timedelta(minutes=85) <= pa[m]).all()
    H = pd.to_datetime(preds.target_hour, utc=True)
    for i, inp in preds.inputs.items():
        for lab in list(inp.get("cpcb_used", {}).values()) + ([inp["cpcb_label"]] if "cpcb_label" in inp else []):
            t = pd.Timestamp(lab)
            assert t < H[i] and t + pd.Timedelta(minutes=80) <= pa[i]
        if "cams_hour" in inp:
            assert pd.Timestamp(inp["cams_hour"]) + pd.Timedelta(minutes=10) <= pa[i]
        for g in inp.get("gains", {}).values():
            if "fitted_at" in g:
                assert pd.Timestamp(g["fitted_at"]) <= pa[i]


def test_truth_known_flag_matches_stream(preds, stream):
    R, _ = stream
    cp = R[R.origin == "caaqms"].copy()
    cp["station"] = cp.sensor_id.str.extract("(fti_kidwai_nagar|nehru_nagar|nsi_kalyanpur)")[0]
    st = cp[cp.pm25.notna()].set_index(["station", "observed_at"]).stored_at
    H = pd.to_datetime(preds.target_hour, utc=True); pa = pd.to_datetime(preds.predicted_at, utc=True)
    tx = pd.Series([st.get((s, h), pd.NaT) for s, h in zip(preds.station, H)], index=preds.index)
    known = tx.notna() & (tx <= pa)
    assert (known == preds.truth_known_at_prediction).all()
    prim = ~preds.truth_known_at_prediction & tx.notna()
    assert (tx[prim] > pa[prim]).all()                 # every primary-scorable row: truth stored after predicted_at


def test_leave_station_out(preds, nearest, replay_out):
    lso = preds[preds.instance.str.startswith("lso:")]
    assert (lso.instance.str[4:] == lso.station).all()
    for _, r in lso.iterrows():
        inp = r.inputs
        assert r.station not in inp.get("cpcb_used", {})
        for g in inp.get("gains", {}).values():
            for a in g.get("anchors", {}):
                assert nearest.get(a) != r.station, (r.model, r.station, a)
    from p1runner import ledger as L
    El = pd.DataFrame(L.read_all(os.path.join(replay_out, "eligibility")))
    for s in ("fti_kidwai_nagar", "nehru_nagar", "nsi_kalyanpur"):
        e = El[El.instance == f"lso:{s}"]
        assert s not in set(e.sensor_id)                                  # held-out CPCB not assessed / used
        near = e[e.sensor_id.map(nearest.get) == s]
        assert (near["class"] != "anchor_eligible").all()
        assert near.reliability_weight.isna().all()                       # its calibration pairs never weighted
    G = json.load(open(os.path.join(replay_out, "state", "gains.json")))
    for day, g in G.items():
        for s, inst in g["instances"].items():
            for m in ("M6", "M7"):
                for v, rec in inst[m].items():
                    assert all(nearest.get(a) != s for a in rec["anchors"]), (day, s, m, a)


def test_leakage_guard_raises(stream, tmp_path, monkeypatch):
    import replay
    from p1runner.runner import Runner, LeakageError
    monkeypatch.setenv("P1_START_HOUR", "2026-10-20T00:00Z")
    replay.write_inputs(str(tmp_path / "in"), *stream, pd.Timestamp("2026-10-20T00:30Z"))
    s = Runner(str(tmp_path / "in"), str(tmp_path / "out")).run()
    assert s["input"]["readings_dropped_stored_after_cut"] > 0        # future rows were present and dropped
    r = Runner(str(tmp_path / "in"), str(tmp_path / "out"))
    from p1runner import ledger as L
    r.pred_ledger = r.fault_ledger = r.elig_ledger = None
    r.load_state(); r.ingest()
    H = pd.Timestamp("2026-10-20T00:00Z")
    r.predict_target(H)                                               # clean: no exception
    assert (r.archive["readings"].stored_at <= r.now).all()
    r.SX.loc[H - pd.Timedelta(hours=1)] += 3600 * 5                   # pretend an input was stored 5 h later
    with pytest.raises(LeakageError):
        r.predict_target(H)
    r.ingest()
    g = r.gains["2026-10-20"]["instances"]["nsi_kalyanpur"]["M6"]["aurassure"]
    near = [a for a in r.meta.index if r.meta.at[a, "ref"] == "nsi_kalyanpur" and r.meta.at[a, "net"] == "aurassure"][0]
    g["anchors"][near] = 10                                           # a held-out station's calibration pair sneaks in
    with pytest.raises(LeakageError):
        r.predict_target(H)


def _truth_file(stream):
    """CPCB truth in the readings.csv format, built from the same simulated stream (generated, never a stale local file)."""
    path = os.path.join(WORK, "truth_cpcb.csv")
    R = stream[0] if isinstance(stream, tuple) else stream
    t = R[R.origin == "caaqms"].copy()
    for c in ("observed_at", "stored_at"):
        t[c] = pd.to_datetime(t[c], utc=True).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    t[["sensor_id", "origin", "lat", "lon", "observed_at", "pm25", "stored_at"]].to_csv(path, index=False)
    return path


def test_replay_score_and_modellab(replay_out, stream, tmp_path):
    import score
    _truth_file(stream)
    em = os.path.join(WORK, "replay", "score")
    rep = score.main(["--out", replay_out, "--truth", os.path.join(WORK, "truth_cpcb.csv"), "--from", "2026-11-01T00:00Z",
                      "--to", "2026-12-01T00:00Z", "--emit", em, "--replay", "--name", "replay_nov"])
    assert rep["leakage_check"]["lines_marked_truth_unknown_but_truth_stored_before_predicted_at"] == 0
    assert rep["population"]["scored_rows"] > 1500
    assert not rep["config_problems"]
    # the generic Model Lab scorer (upstream copy if present, else the vendored identical copy) reproduces the numbers
    up = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/mono-imp/components/system/engines/experiment-scorer"
    import importlib.util
    path = os.path.join(up, "scorer.py") if os.path.exists(os.path.join(up, "scorer.py")) else os.path.join(ROOT, "p1runner", "modellab_scorer.py")
    spec = importlib.util.spec_from_file_location("ml_scorer", path); ml = importlib.util.module_from_spec(spec); spec.loader.exec_module(ml)
    cfg = json.load(open(os.path.join(em, "replay_nov_config.json")))
    t = [json.loads(l) for l in open(os.path.join(em, "replay_nov_truth.ndjson"))]
    p = [json.loads(l) for l in open(os.path.join(em, "replay_nov_predictions.ndjson"))]
    out = ml.score(cfg, t, p)
    assert out["common_population"] == rep["metrics"]["common_population"]
    for m in cfg["models"]:
        assert out["models"][m]["common"]["mae"] == rep["metrics"]["models"][m]["common"]["mae"]


def test_atmos_excluded(preds, stream, replay_out):
    R, _ = stream
    atmos = set(R[R.origin == "atmos"].sensor_id)
    assert atmos
    for inp in preds.inputs:
        assert inp["excluded_origins"] == {"atmos": "atmos_timestamp_offset_unresolved"}
        used = set(inp.get("neighbours", {}))
        for g in inp.get("gains", {}).values():
            used |= set(g.get("anchors", {}))
        assert not used & atmos
    runs = [json.loads(l) for f in sorted(os.listdir(os.path.join(replay_out, "runs"))) for l in open(os.path.join(replay_out, "runs", f))]
    assert all(r["excluded_rows"]["atmos"] > 0 for r in runs[-24:])
