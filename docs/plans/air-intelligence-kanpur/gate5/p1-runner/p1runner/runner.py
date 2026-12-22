"""P1 prospective shadow-validation runner (protocol: gate5/p1-protocol.md, amendments AM-1 and AM-2 in
config/p1_runner_config.json).

One invocation = one run at the time given in IN_DIR/now.txt:
  1. read IN_DIR/readings.csv and IN_DIR/cams.csv; drop every row stored after the data cut (now);
  2. merge them into the runner's own archive (state/, so detector baselines survive the 21-day input window);
  3. once a day (first run at or after 00:30 UTC): eligibility assessments, daily gains (M6, M7), conformal
     quantiles (M6-M8), the weekly fault-injection shadow refit;
  4. predict every target hour H not yet predicted for which low-cost hour H-1 is stored, H <= now;
  5. append the predictions to OUT_DIR/predictions/<date>.ndjson (sha256 hash chain), then save state.
Every prediction passes a leakage guard that raises LeakageError if any input was stored after predicted_at, if a
CPCB label >= H was used, or if a leave-station-out instance touched its held-out station's data or calibration pairs.
Reads only IN_DIR and its own package; writes only under OUT_DIR. No network access is needed or used.
"""
import argparse
import datetime as _dt
import fcntl
import hashlib
import json
import math
import os
import pickle
import sys

import numpy as np
import pandas as pd

from . import eligibility as E
from . import eligibility_v11 as V
from . import ledger as L
from . import qa as Q

PKG = os.path.dirname(os.path.abspath(__file__))
CFG_DIR = os.path.join(PKG, "config")
CONFIG_FILES = ["p1_models.json", "p1_runner_config.json", "fault_schedule.json"]
CODE_FILES = ["runner.py", "qa.py", "eligibility.py", "eligibility_v11.py", "detectors.py", "ledger.py"]
LSO_MODELS = ["M1", "M2", "M2c", "M3", "M4", "M5", "M6", "M7", "M8"]
EPOCH = pd.Timestamp("1970-01-01", tz="UTC")


class LeakageError(AssertionError):
    """Raised when a prediction would use information not available at predicted_at, or break leave-station-out."""


# ----------------------------------------------------------------------------------------------------- utilities
def iso(ts):
    return None if ts is None or pd.isna(ts) else pd.Timestamp(ts).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def ts(s):
    return pd.Timestamp(s).tz_convert("UTC") if pd.Timestamp(s).tzinfo else pd.Timestamp(s).tz_localize("UTC")


def num(x, nd=4):
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return round(f, nd) if math.isfinite(f) else None


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def km(lat1, lon1, lat2, lon2):
    p = np.pi / 180
    a = 0.5 - np.cos((lat2 - lat1) * p) / 2 + np.cos(lat1 * p) * np.cos(lat2 * p) * (1 - np.cos((lon2 - lon1) * p)) / 2
    return 12742 * np.arcsin(np.sqrt(a))


def atomic_write(path, data, binary=False):
    tmp = path + ".tmp"
    with open(tmp, "wb" if binary else "w") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def load_configs():
    raw = {f: open(os.path.join(CFG_DIR, f), "rb").read() for f in CONFIG_FILES}
    h = hashlib.sha256()
    for f in CONFIG_FILES:
        h.update(f"{f}:{sha_bytes(raw[f])}\n".encode())
    code = hashlib.sha256()
    for f in CODE_FILES:
        code.update(f"{f}:{sha_bytes(open(os.path.join(PKG, f), 'rb').read())}\n".encode())
    return ({k: json.loads(v) for k, v in raw.items()}, h.hexdigest(), code.hexdigest(),
            {f: sha_bytes(raw[f]) for f in CONFIG_FILES})


def station_of(sensor_id, stations):
    for s in stations:
        if s in sensor_id:
            return s
    return None


# ------------------------------------------------------------------------------------------------------- inputs
READ_COLS = ["sensor_id", "origin", "lat", "lon", "observed_at", "pm25", "stored_at"]
CAMS_COLS = ["hour", "pm25", "stored_at"]


def _times(s):
    return pd.to_datetime(s, utc=True, format="ISO8601")


def read_inputs(in_dir, now):
    r = pd.read_csv(os.path.join(in_dir, "readings.csv"), dtype={"sensor_id": str, "origin": str})
    miss = [c for c in READ_COLS if c not in r.columns]
    if miss:
        raise ValueError(f"readings.csv lacks columns {miss}")
    r = r[READ_COLS].copy()
    r["observed_at"] = _times(r.observed_at); r["stored_at"] = _times(r.stored_at)
    r["pm25"] = pd.to_numeric(r.pm25, errors="coerce")
    c = pd.read_csv(os.path.join(in_dir, "cams.csv"))
    miss = [k for k in CAMS_COLS if k not in c.columns]
    if miss:
        raise ValueError(f"cams.csv lacks columns {miss}")
    c = c[CAMS_COLS].copy()
    c["hour"] = _times(c.hour); c["stored_at"] = _times(c.stored_at); c["pm25"] = pd.to_numeric(c.pm25, errors="coerce")
    fr, fc = int((r.stored_at > now).sum()), int((c.stored_at > now).sum())
    # availability rule: nothing stored after the data cut is ever read further
    return r[r.stored_at <= now], c[c.stored_at <= now], {"readings_rows": int(len(r)), "readings_dropped_stored_after_cut": fr,
                                                          "cams_rows": int(len(c)), "cams_dropped_stored_after_cut": fc}


def asof(df, cut, keys):
    d = df[df.stored_at <= cut]
    return d.sort_values("stored_at", kind="mergesort").drop_duplicates(keys, keep="last")


# ---------------------------------------------------------------------------------------------------- the runner
class Runner:
    def __init__(self, in_dir, out_dir, now=None):
        self.in_dir, self.out = in_dir, os.path.abspath(out_dir)
        self.now = ts(now if now is not None else open(os.path.join(in_dir, "now.txt")).read().strip())
        self.cfgs, self.config_sha, self.code_sha, self.cfg_file_sha = load_configs()
        self.mc, self.rc, self.fs = self.cfgs["p1_models.json"], self.cfgs["p1_runner_config.json"], self.cfgs["fault_schedule.json"]
        self.commit = os.environ.get("P1_PROTOCOL_COMMIT", "UNSET")
        self.state_dir = os.path.join(self.out, "state")
        for d in ("predictions", "estimates", "eligibility", "faults", "state", "runs"):
            os.makedirs(os.path.join(self.out, d), exist_ok=True)

    # --------------------------------------------------------------------------------------------- state
    def _sp(self, name):
        return os.path.join(self.state_dir, name)

    def load_state(self):
        def js(name, default):
            p = self._sp(name)
            return json.load(open(p)) if os.path.exists(p) else default
        self.state = js("state.json", {})
        self.gains = js("gains.json", {})
        self.stations = js("stations.json", {})
        self.archive = None
        p = self._sp("archive.pkl")
        if os.path.exists(p):
            try:
                self.archive = pickle.load(open(p, "rb"))
            except Exception as e:  # noqa: BLE001  (a corrupt archive is rebuilt from the input window)
                self.state.setdefault("warnings", []).append(f"archive unreadable ({type(e).__name__}); rebuilt from input window")

    def save_state(self):
        atomic_write(self._sp("gains.json"), json.dumps(self.gains, sort_keys=True))
        atomic_write(self._sp("stations.json"), json.dumps(self.stations, sort_keys=True))
        atomic_write(self._sp("archive.pkl"), pickle.dumps(self.archive, protocol=4), binary=True)
        atomic_write(self._sp("state.json"), json.dumps(self.state, sort_keys=True, indent=1))

    # --------------------------------------------------------------------------------------------- data
    def ingest(self):
        r, c, self.input_stats = read_inputs(self.in_dir, self.now)
        al = self.rc["origin_aliases"]
        r["origin"] = r.origin.map(lambda o: next((v for k, v in al.items() if k in str(o).lower()), str(o).lower()))
        keep_from = self.now - pd.Timedelta(days=self.rc["archive_days"])
        if self.archive is None:
            self.archive = {"readings": r.iloc[:0].copy(), "cams": c.iloc[:0].copy()}
        A = pd.concat([self.archive["readings"], r], ignore_index=True)
        A = A.drop_duplicates(["sensor_id", "observed_at", "stored_at"], keep="last")
        A = A[A.observed_at >= keep_from]
        C = pd.concat([self.archive["cams"], c], ignore_index=True).drop_duplicates(["hour", "stored_at"], keep="last")
        C = C[C.hour >= keep_from]
        self.archive = {"readings": A.reset_index(drop=True), "cams": C.reset_index(drop=True)}
        self.build_views()

    def build_views(self):
        """As-of views at the data cut: wide hourly frames of values, QA and stored-at (seconds)."""
        cut = self.now
        A = asof(self.archive["readings"], cut, ["sensor_id", "observed_at"])
        A = A[A.observed_at <= cut.floor("h")]
        excl = self.rc["excluded_origins"]
        self.excluded_rows = {o: int((A.origin == o).sum()) for o in excl}
        lc_nets, ref = self.rc["lowcost_networks"], self.rc["reference_origin"]
        lc = A[A.origin.isin(lc_nets) & ~A.origin.isin(list(excl))]
        cp = A[A.origin == ref]
        start = A.observed_at.min().floor("h") if len(A) else cut.floor("h")
        idx = pd.date_range(start, cut.floor("h"), freq="h")
        self.idx = idx

        def wide(d, col):
            if not len(d):
                return pd.DataFrame(index=idx)
            return d.pivot(index="observed_at", columns="sensor_id", values=col).reindex(idx)
        lc = lc.assign(st=(lc.stored_at - EPOCH).dt.total_seconds())
        cp = cp.assign(st=(cp.stored_at - EPOCH).dt.total_seconds())
        self.X = wide(lc, "pm25").astype(float)
        self.SX = wide(lc, "st").astype(float)
        last = lc.sort_values("observed_at").drop_duplicates("sensor_id", keep="last").set_index("sensor_id")
        self.net = last.origin.reindex(self.X.columns)
        self.okX, self.qaflags = Q.qa_ok(self.X, self.net, self.rc["qa"])
        # CPCB: columns = station short names
        cp = cp.assign(station=cp.sensor_id.map(lambda s: station_of(s, self.rc["stations"])))
        cp = cp[cp.station.notna()]
        for s, g in cp.sort_values("observed_at").groupby("station"):
            self.stations[s] = {"sensor_id": g.sensor_id.iloc[-1], "lat": float(g.lat.iloc[-1]), "lon": float(g.lon.iloc[-1])}
        CPr = cp.pivot(index="observed_at", columns="station", values="pm25").reindex(idx) if len(cp) else pd.DataFrame(index=idx)
        self.CPraw = CPr.reindex(columns=self.rc["stations"]).astype(float)
        self.SCP = (cp.pivot(index="observed_at", columns="station", values="st").reindex(idx) if len(cp) else pd.DataFrame(index=idx)).reindex(columns=self.rc["stations"]).astype(float)
        okC, _ = Q.qa_ok(self.CPraw, pd.Series(dtype=object), {**self.rc["qa"], "clip": {**self.rc["qa"]["clip"], "networks": []}})
        self.CP = self.CPraw.where(okC)
        # sensor metadata: nearest reference station (by position; computed, never hand-set)
        meta = pd.DataFrame({"lat": last.lat.reindex(self.X.columns), "lon": last.lon.reindex(self.X.columns), "net": self.net})
        st = {s: v for s, v in self.stations.items() if s in self.rc["stations"]}
        if st:
            D = pd.DataFrame({s: km(meta.lat.values, meta.lon.values, v["lat"], v["lon"]) for s, v in st.items()}, index=meta.index)
            meta["ref"] = D.idxmin(axis=1); meta["ref_km"] = D.min(axis=1)
        else:
            meta["ref"] = None; meta["ref_km"] = np.inf
        self.meta = meta
        Cm = asof(self.archive["cams"], cut, ["hour"])
        self.cams = Cm.set_index("hour").sort_index()

    # --------------------------------------------------------------------------------------------- daily refit
    def _cut_before(self, F, D, fill):
        G = F.loc[:D].copy()
        if D in G.index:
            G.loc[D] = fill
        return G

    def _instance_refit(self, D, Xd, okd, CPd, Hh, days, inst, cp_prev):
        """Eligibility v1.1 classes + M6/M7 gains for one instance (inst = held-out station or None)."""
        meta = self.meta
        CP_i = CPd.drop(columns=[inst]) if inst else CPd
        if inst is not None and inst in CP_i.columns:
            raise LeakageError(f"LSO {inst}: held-out CPCB present in the eligibility/gain inputs")
        meta_lc = meta.dropna(subset=["ref"])
        meta_i = meta_lc[meta_lc.ref != inst] if inst else meta_lc
        Rf, LRH, cand_i = E.reference_evidence(Xd, okd, CP_i, meta_i, days, lag=1)
        cand_full = list(meta_lc[(meta_lc.ref_km <= E.RULES["anchor_max_km"]) & meta_lc.net.isin(E.LC)].index.intersection(Xd.columns))
        refs = [r for r in CPd.columns if r != inst]
        cls = V.classify(Hh, Rf, meta_lc.reindex(Xd.columns), days, list(Xd.columns), cand_full, exclude_ref=inst,
                         cpcb_ids=refs, cp_prev_day_ok=cp_prev)
        clsmap = dict(zip(cls.sensor_id, cls["class"]))
        weights = {a: float(E.reliability_weight(Hh, Rf, D, a)) for a in cand_i}
        gains = {"M6": {}, "M7": {}}
        for v in self.rc["lowcost_networks"]:
            pv = [a for a in cand_i if meta.at[a, "net"] == v]
            if inst is not None and any(meta.at[a, "ref"] == inst for a in pv):
                raise LeakageError(f"LSO {inst}: a calibration pair of the held-out station entered the anchor pool")
            lg, n, na = E.network_gain(LRH, D, pv, "pooled_median") if pv else (np.nan, 0, 0)
            gains["M6"][v] = {"log_gain": num(lg, 6), "n_pairs": int(n), "anchors": {a: int(LRH.loc[(LRH.index >= D - pd.Timedelta(hours=E.WIN_H)) & (LRH.index < D), a].notna().sum()) for a in pv}}
            keep = [a for a in pv if clsmap.get(a) not in V.HARD_GATE]
            lg7, n7, det = V.network_gain(LRH, D, keep, weights) if keep else (np.nan, 0, {})
            gains["M7"][v] = {"log_gain": num(lg7, 6), "n_pairs": int(n7), "anchors": {a: det[a]["weight"] for a in det},
                              "anchor_detail": det, "gated_out": {a: clsmap.get(a) for a in pv if a not in keep}}
        return cls, weights, gains, cand_full

    def refit(self, D):
        Dk = D.strftime("%Y-%m-%d")
        Xd = self._cut_before(self.X, D, np.nan); okd = self._cut_before(self.okX, D, False)
        CPd = self._cut_before(self.CP, D, np.nan)
        days = pd.DatetimeIndex([D])
        net = self.net.reindex(Xd.columns)
        Hh, _ = E.health_evidence(Xd, okd, net, days)
        prev = CPd[(CPd.index >= D - pd.Timedelta(days=1)) & (CPd.index < D)]
        cp_prev = pd.DataFrame([prev.notna().sum().to_dict()], index=days)
        rec = {"day": Dk, "fitted_at": iso(self.now), "data_cut": iso(self.now), "data_before": iso(D),
               "inputs_max_stored_at": iso(EPOCH + pd.Timedelta(seconds=float(np.nanmax(self._cut_before(self.SX, D, np.nan).to_numpy())))) if self.SX.size else None,
               "eligibility_version": V.VERSION, "instances": {}, "conformal": {}}
        elig_lines = []
        for inst in [None] + self.rc["stations"]:
            cls, weights, gains, cand = self._instance_refit(D, Xd, okd, CPd, Hh, days, inst, cp_prev)
            iname = "network" if inst is None else f"lso:{inst}"
            if inst is not None:
                rec["instances"][inst] = gains
            for _, r in cls.iterrows():
                elig_lines.append({"schema": "p1-eligibility-1", "day": Dk, "instance": iname, "sensor_id": r.sensor_id,
                                   "class": r["class"], "reasons": list(r.reasons),
                                   "evidence": {k: num(v) for k, v in r.evidence.items()},
                                   "reliability_weight": num(weights.get(r.sensor_id)) if r.sensor_id in weights else None,
                                   "candidate_anchor": r.sensor_id in cand, "window_utc": [str(x) for x in r.window],
                                   "rules_version": V.VERSION, "base_rules_version": V.BASE_VERSION,
                                   "assessed_at": iso(self.now), "protocol_commit": self.commit, "config_sha256": self.config_sha})
            if inst is None:
                self._network_classes = (cls, weights)
        for s in self.rc["stations"]:
            rec["conformal"][s] = self.conformal(D, s)
        fault = self.fault_refit(D, Xd, okd, CPd, days, net, cp_prev)
        if fault:
            rec["fault"] = fault
        self.gains[Dk] = rec
        self.elig_ledger.append(f"{Dk}.ndjson", elig_lines)
        self.state["last_refit_day"] = Dk

    def conformal(self, D, station):
        """Split-conformal log-residual quantiles per model from the instance's own out-of-sample past residuals."""
        out = {}
        lo_t, hi_t = self.mc["intervals"]["levels"]
        win0 = D - pd.Timedelta(days=self.rc["conformal_window_days"])
        recs = self._recent_predictions(win0)
        for m in self.rc["conformal_models"]:
            res, dd = [], set()
            for r in recs:
                if r["model"] != m or r["station"] != station or r["y_pred"] is None or r["truth_known_at_prediction"]:
                    continue
                H = ts(r["target_hour"])
                if not (win0 <= H < D) or H not in self.CP.index:
                    continue
                y = self.CP.at[H, station]; st = self.SCP.at[H, station]
                if not np.isfinite(y) or not np.isfinite(st):
                    continue
                st_ts = EPOCH + pd.Timedelta(seconds=float(st))
                if not (ts(r["predicted_at"]) < st_ts <= self.now):     # out-of-sample and known by the refit
                    continue
                res.append(math.log(max(y, 1.0) / max(r["y_pred"], 1.0))); dd.add(H.floor("D"))
            n = len(res)
            if n == 0 or len(dd) < self.mc["intervals"]["min_days"]:
                out[m] = {"q_lo": None, "q_hi": None, "n": n, "days": len(dd)}
                continue
            a = np.sort(np.array(res))
            ql = np.quantile(a, max(0.0, math.floor((n + 1) * lo_t) / n), method="lower")
            qh = np.quantile(a, min(1.0, math.ceil((n + 1) * hi_t) / n), method="higher")
            out[m] = {"q_lo": num(ql, 6), "q_hi": num(qh, 6), "n": n, "days": len(dd)}
        return out

    def _recent_predictions(self, since):
        out = []
        pdir = os.path.join(self.out, "predictions")
        for f in sorted(os.listdir(pdir)):
            if f.endswith(".ndjson") and f[:10] >= (since - pd.Timedelta(days=2)).strftime("%Y-%m-%d"):
                with open(os.path.join(pdir, f)) as fh:
                    out.extend(json.loads(l) for l in fh if l.strip())
        return out

    # --------------------------------------------------------------------------------------------- faults (7)
    def fault_week(self, t):
        for w in self.fs["weeks"]:
            if ts(w["onset"]) <= t < ts(w["end"]):
                return w
        return None

    def inject(self, X, anchor, w):
        if anchor not in X.columns:
            return X
        X = X.copy(); x = X[anchor].copy(); on = ts(w["onset"]); m = x.index >= on
        k = w["fault"]
        if k == "gain_x0.4":
            x[m] = x[m] * 0.4
        elif k == "gain_x2":
            x[m] = x[m] * 2.0
        elif k == "drift_2pct_per_day":
            dd = (x.index[m] - on) / pd.Timedelta(days=1)
            x[m] = x[m] * np.power(1 + 0.02 * w["drift_sign"], np.asarray(dd, float))
        elif k == "timing_shift_+1h":
            x[m] = x.shift(1)[m]
        elif k == "frozen":
            pre = x[~m].dropna()
            if len(pre):
                x[m] = np.where(x[m].notna(), pre.iloc[-1], np.nan)
        X[anchor] = x
        return X

    def fault_refit(self, D, Xd, okd, CPd, days, net, cp_prev):
        w = self.fault_week(D)
        if w is None:
            return None
        fstate = self.state.setdefault("fault_anchor", {})
        if w["iso_week"] not in fstate:
            cls, weights = self._network_classes
            elig = sorted(cls[cls["class"] == "anchor_eligible"].sensor_id)
            if not elig:
                elig = sorted(a for a, v in weights.items() if v > 0 and dict(zip(cls.sensor_id, cls["class"])).get(a) not in V.HARD_GATE)
            if not elig:
                fstate[w["iso_week"]] = None
            else:
                rng = np.random.default_rng(w["seed"])
                fstate[w["iso_week"]] = elig[int(rng.integers(len(elig)))]
        anchor = fstate[w["iso_week"]]
        if anchor is None:
            return {"iso_week": w["iso_week"], "fault": w["fault"], "anchor": None, "note": "no eligible anchor at onset"}
        Xf = self.inject(Xd, anchor, w)
        Hf, _ = E.health_evidence(Xf, okd, net, days)
        inst = {}
        for s in self.rc["stations"]:
            cls, weights, gains, _ = self._instance_refit(D, Xf, okd, CPd, Hf, days, s, cp_prev)
            gains["injected_anchor_class"] = dict(zip(cls.sensor_id, cls["class"])).get(anchor)
            gains["injected_anchor_weight"] = num(weights.get(anchor))
            inst[s] = gains
        return {"iso_week": w["iso_week"], "fault": w["fault"], "seed": w["seed"], "anchor": anchor, "instances": inst}

    # --------------------------------------------------------------------------------------------- hourly prediction
    def gain_for(self, H, station, model, network, fault=False):
        """Gain record valid for target H (refit of day(H), carried forward <= 3 days), or None."""
        Dh = H.floor("D")
        for back in range(0, E.RULES["gain_carry_forward_days"] + 1):
            g = self.gains.get((Dh - pd.Timedelta(days=back)).strftime("%Y-%m-%d"))
            if not g:
                continue
            src = g.get("fault", {}).get("instances", {}) if fault else g["instances"]
            r = src.get(station, {}).get(model, {}).get(network)
            if r and r.get("log_gain") is not None:
                if ts(g["fitted_at"]) > self.now:
                    raise LeakageError("gain fitted after predicted_at")
                return dict(r, fit_day=g["day"], age_days=back, fitted_at=g["fitted_at"])
        return None

    def conformal_for(self, H, station, model):
        Dh = H.floor("D")
        for back in range(0, E.RULES["gain_carry_forward_days"] + 1):
            g = self.gains.get((Dh - pd.Timedelta(days=back)).strftime("%Y-%m-%d"))
            if g and g["conformal"].get(station, {}).get(model, {}).get("q_lo") is not None:
                return g["conformal"][station][model]
        return None

    def _lc_row(self, lc_hour, X=None):
        X = self.X if X is None else X
        if lc_hour not in X.index:
            return pd.Series(dtype=float), pd.Series(dtype=bool), pd.Series(dtype=float)
        return X.loc[lc_hour], self.okX.loc[lc_hour], self.SX.loc[lc_hour]

    def _calibrated(self, vals, ok, model, H, station, fault=False):
        cal, gi = {}, {}
        for v in self.rc["lowcost_networks"]:
            cols = [c for c in vals.index if self.net.get(c) == v and ok.get(c, False) and np.isfinite(vals[c])]
            if not cols:
                continue
            if model == "M5":
                g = self.mc["M5_static_gain_per_network"].get(v)
                if g is None:
                    continue
                gi[v] = {"gain": g, "static": True}
                lg = math.log(g)
            else:
                r = self.gain_for(H, station, model, v, fault)
                if r is None:
                    continue
                if any(self.meta.at[a, "ref"] == station for a in r["anchors"] if a in self.meta.index):
                    raise LeakageError(f"LSO {station}: gain uses a calibration pair of the held-out station")
                lg = r["log_gain"]
                gi[v] = {"log_gain": r["log_gain"], "gain": num(math.exp(lg), 4), "fit_day": r["fit_day"], "age_days": r["age_days"],
                         "n_pairs": r["n_pairs"], "anchors": r["anchors"]}
                if "gated_out" in r:
                    gi[v]["gated_out"] = r["gated_out"]
            for c in cols:
                cal[c] = vals[c] / math.exp(lg)
        return pd.Series(cal, dtype=float), gi

    def predict_target(self, H, Xover=None, fault=False):
        """All model outputs for target hour H. Returns list of (station, model, instance, y, extra dict)."""
        lc_hour = H - pd.Timedelta(hours=1)
        X = self.X if Xover is None else Xover
        vals, ok, st = self._lc_row(lc_hour, X)
        nmin = self.rc["min_sensors_city"]
        out = []
        maxst = lambda cols: float(np.nanmax(st.reindex(list(cols)).to_numpy())) if len(cols) else None
        raw = vals.dropna(); okv = vals[ok.reindex(vals.index, fill_value=False)].dropna()
        city = {}
        if not fault:
            city["M3"] = (float(raw.median()) if len(raw) >= nmin else None, {"n_sensors": int(len(raw))}, maxst(raw.index), "fewer than 5 sensors")
            city["M4"] = (float(okv.median()) if len(okv) >= nmin else None, {"n_sensors": int(len(okv))}, maxst(okv.index), "fewer than 5 QA-ok sensors")
            c5, g5 = self._calibrated(vals, ok, "M5", H, None)
            city["M5"] = (float(c5.median()) if len(c5) >= nmin else None, {"n_sensors": int(len(c5)), "gains": g5}, maxst(c5.index), "fewer than 5 calibrated sensors")
            # CAMS
            cm = self.cams[(self.cams.index <= H) & (self.cams.index >= H - pd.Timedelta(hours=self.rc["cams_max_age_h"]))].dropna(subset=["pm25"])
            if len(cm):
                ch, cv, cst = cm.index[-1], float(cm.pm25.iloc[-1]), cm.stored_at.iloc[-1]
                a, b = self.mc["M2c_cams_correction"]["a"], self.mc["M2c_cams_correction"]["b"]
                city["M2"] = (cv, {"cams_hour": iso(ch)}, (cst - EPOCH).total_seconds(), None)
                city["M2c"] = (math.exp(a + b * math.log(max(cv, 0.1))), {"cams_hour": iso(ch)}, (cst - EPOCH).total_seconds(), None)
            else:
                city["M2"] = city["M2c"] = (None, {}, None, "no CAMS value stored within 6 h")
        for s in self.rc["stations"]:
            sl = self.stations.get(s)
            per = dict(city)
            for m in (["M6", "M7"] if fault else ["M6", "M7"]):
                c, gi = self._calibrated(vals, ok, m, H, s, fault)
                per[m] = (float(c.median()) if len(c) >= nmin else None, {"n_sensors": int(len(c)), "gains": gi}, maxst(c.index),
                          "no network gain" if not gi else "fewer than 5 calibrated sensors")
                if m == "M7":
                    c7 = c
            if not fault:
                # M8: M7 regional + neighbourhood residual at the held-out station's position
                if per["M7"][0] is not None and sl:
                    cityv = per["M7"][0]
                    d = pd.Series(km(self.meta.lat.reindex(c7.index).values, self.meta.lon.reindex(c7.index).values, sl["lat"], sl["lon"]), index=c7.index)
                    nb = d.sort_values(kind="mergesort").index[: self.mc["M8"]["k_neighbours"]]
                    w = self.mc["M8"]["shared_fraction"] * np.exp(-d[nb] / self.mc["M8"]["decorrelation_km"])
                    lres = np.log(c7[nb] / cityv)
                    res = float((w * lres).sum() / (1 + w.sum()))
                    per["M8"] = (cityv * math.exp(res), {"n_sensors": int(len(c7)), "neighbours": {k: num(d[k], 3) for k in nb},
                                                          "residual_log": num(res, 5), "gains": per["M7"][1]["gains"]}, per["M7"][2], None)
                else:
                    per["M8"] = (None, {"n_sensors": per["M7"][1]["n_sensors"]}, None, "M7 unavailable")
                # M0 / M1: CPCB labels <= H-1 only, QA-ok, last value within 24 h
                lo = H - pd.Timedelta(hours=self.rc["cpcb_last_value_max_age_h"])
                win = self.CP[(self.CP.index >= lo) & (self.CP.index <= H - pd.Timedelta(hours=1))]

                def last(stn):
                    if stn not in win.columns:
                        return None
                    v = win[stn].dropna()
                    if not len(v):
                        return None
                    return float(v.iloc[-1]), v.index[-1], float(self.SCP.at[v.index[-1], stn])
                l0 = last(s)
                per["M0"] = ((l0[0], {"cpcb_label": iso(l0[1])}, l0[2], None) if l0 else (None, {}, None, "no QA-ok CPCB value in the last 24 h"))
                vs, ws, used, sts = [], [], {}, []
                for o in self.rc["stations"]:
                    if o == s or o not in self.stations:
                        continue
                    lv = last(o)
                    if lv:
                        dk = km(sl["lat"], sl["lon"], self.stations[o]["lat"], self.stations[o]["lon"])
                        vs.append(lv[0]); ws.append(1 / dk ** 2); used[o] = iso(lv[1]); sts.append(lv[2])
                per["M1"] = ((float(np.dot(vs, ws) / np.sum(ws)), {"cpcb_used": used}, max(sts), None) if vs else (None, {}, None, "no other station value in the last 24 h"))
            truth_known = bool(H in self.CPraw.index and np.isfinite(self.CPraw.at[H, s]))
            lc_present = bool(len(raw) > 0)
            present = {"M3": lc_present, "M4": lc_present, "M5": lc_present, "M6": lc_present, "M7": lc_present, "M8": lc_present}
            if not fault:
                cams_ok = per["M2"][0] is not None
                present.update({"M0": per["M0"][0] is not None, "M1": per["M1"][0] is not None, "M2": cams_ok, "M2c": cams_ok})
                # robustness strata (protocol 4): anchors in use, hours since the last anchor pair, reference ages
                g7 = per["M7"][1].get("gains", {})
                per["M7"][1]["n_anchors_weighted"] = int(sum(1 for g in g7.values() for w in g["anchors"].values() if w and w > 0))
                per["M7"][1]["hours_since_anchor_pair"] = self.hours_since_pair(H, s, g7)
                ages = {o: self.cpcb_age(H, o) for o in self.rc["stations"] if o != s}
                per["M1"][1]["other_station_age_h"] = ages
                per["M1"][1]["stations_offline"] = int(sum(1 for v in ages.values() if v is None or v > self.rc["freshness"]["reference_offline_h"]))
            models = ["M6", "M7"] if fault else ["M0"] + LSO_MODELS
            for m in models:
                y, inp, mst, why = per[m]
                inp = dict(inp)
                inp["excluded_origins"] = self.rc["excluded_origins"]
                if m in ("M3", "M4", "M5", "M6", "M7", "M8"):
                    inp["lc_hour"] = iso(lc_hour)
                    if not lc_present:
                        why = f"low-cost hour {iso(lc_hour)} not stored at issuance"
                rec = {"target_hour": iso(H), "station": s, "model": m + ("_fault" if fault else ""),
                       "instance": "at_station" if m == "M0" else f"lso:{s}", "y_pred": num(y, 3),
                       "null_reason": None if y is not None else why, "inputs": inp,
                       "inputs_max_stored_at": iso(EPOCH + pd.Timedelta(seconds=mst)) if mst is not None else None,
                       "truth_known_at_prediction": truth_known, "inputs_present": present.get(m, True),
                       "target_definition": "CPCB label hour"}
                if m in self.rc["conformal_models"] and not fault:
                    q = self.conformal_for(H, s, m)
                    if y is not None and q:
                        rec["pred_lo"] = num(y * math.exp(q["q_lo"]), 3); rec["pred_hi"] = num(y * math.exp(q["q_hi"]), 3)
                        rec["interval"] = {"q_lo": q["q_lo"], "q_hi": q["q_hi"], "n_residuals": q["n"], "days": q["days"]}
                    else:
                        rec["pred_lo"] = rec["pred_hi"] = None
                self.guard(rec, H, s)
                out.append(rec)
        return out

    def hours_since_pair(self, H, station, gains):
        """Hours between target H and the label of the newest QA-ok (LC_t, CPCB_t+1) pair of any weighted anchor,
        pair label <= H-1 and stored by the data cut (CP holds as-of values only)."""
        best = None
        for g in gains.values():
            for a, w in g.get("anchors", {}).items():
                if not w or a not in self.X.columns:
                    continue
                ref = self.meta.at[a, "ref"]
                if ref == station or ref not in self.CP.columns:
                    continue
                m = self.okX[a] & self.CP[ref].shift(-1).notna()
                m = m[m.index <= H - pd.Timedelta(hours=2)]
                idx = m.index[m.to_numpy()]
                if len(idx) and (best is None or idx[-1] > best):
                    best = idx[-1]
        return None if best is None else float((H - best - pd.Timedelta(hours=1)) / pd.Timedelta(hours=1))

    def cpcb_age(self, H, station):
        """Age (h) at target H of the station's newest QA-ok CPCB label <= H-1 (None if none within 24 h)."""
        if station not in self.CP.columns:
            return None
        v = self.CP[station]
        v = v[(v.index <= H - pd.Timedelta(hours=1)) & (v.index >= H - pd.Timedelta(hours=self.rc["cpcb_last_value_max_age_h"]))].dropna()
        return None if not len(v) else float((H - v.index[-1]) / pd.Timedelta(hours=1))

    def sources(self, H):
        """Per-stream presence and freshness at issuance for target H (source availability, protocol 4/AM-3)."""
        lc_hour = H - pd.Timedelta(hours=1)
        have = self.X.index[self.X.notna().any(axis=1) & (self.X.index <= lc_hour)] if len(self.X.columns) else []
        n_ok = int(self.okX.loc[lc_hour].sum()) if lc_hour in self.okX.index else 0
        cm = self.cams[(self.cams.index <= H)].dropna(subset=["pm25"])
        return {"lowcost": {"hour": iso(lc_hour), "present": bool(len(have) and have[-1] == lc_hour), "n_qa_ok": n_ok,
                            "newest_hour_age_h": float((H - have[-1]) / pd.Timedelta(hours=1)) if len(have) else None},
                "cpcb_age_h": {s: self.cpcb_age(H, s) for s in self.rc["stations"]},
                "cams_age_h": float((H - cm.index[-1]) / pd.Timedelta(hours=1)) if len(cm) else None,
                "data_age_at_issuance_h": {"lowcost_hour_end": float((self.now - H) / pd.Timedelta(hours=1)),
                                           "note": "predicted_at minus the end of low-cost hour H-1"}}

    def build_E(self, H, station, recs, src):
        """The fallback estimate E for (station, H) from the model lines available now. Never replaces them."""
        fb = self.rc["fallback_E"]
        by = {r["model"]: r for r in recs if r["station"] == station}
        unavailable = {}
        chosen = None
        for rank, m in enumerate(fb["order"], 1):
            r = by.get(m)
            if r is None:
                unavailable[m] = "not issued at this time (low-cost hour H-1 not stored yet)"
                continue
            if r["y_pred"] is None:
                unavailable[m] = r["null_reason"]
                continue
            if m == "M0":
                age = (H - ts(r["inputs"]["cpcb_label"])) / pd.Timedelta(hours=1)
                if age > fb["persistence_max_age_h"]:
                    unavailable[m] = f"persistence value {age:.0f} h old (> {fb['persistence_max_age_h']} h)"
                    continue
            chosen = (rank, m, r)
            break
        e = {"target_hour": iso(H), "station": station, "model": "E", "instance": "operational_fallback",
             "label": fb["label"], "higher_levels_unavailable": unavailable, "input_freshness": src,
             "target_definition": "CPCB label hour"}
        if chosen is None:
            e.update(method=None, method_rank=None, y_pred=None, validity_limits=None, null_reason="no level of the hierarchy available",
                     inputs_max_stored_at=None, truth_known_at_prediction=any(r["truth_known_at_prediction"] for r in by.values()))
            return e
        rank, m, r = chosen
        e.update(method=m, method_rank=rank, y_pred=r["y_pred"], validity_limits=fb["validity_limits"][m], null_reason=None,
                 inputs_max_stored_at=r["inputs_max_stored_at"],
                 truth_known_at_prediction=r["truth_known_at_prediction"],
                 pred_lo=r.get("pred_lo"), pred_hi=r.get("pred_hi"))
        return e

    def guard(self, rec, H, station):
        """Leakage guard: raises LeakageError; called for every line before it can be committed."""
        if rec["inputs_max_stored_at"] is not None and ts(rec["inputs_max_stored_at"]) > self.now:
            raise LeakageError(f"{rec['model']} {rec['target_hour']} {station}: input stored at {rec['inputs_max_stored_at']} > predicted_at {iso(self.now)}")
        inp = rec["inputs"]
        if "lc_hour" in inp and ts(inp["lc_hour"]) >= H:
            raise LeakageError("low-cost hour not before the target")
        labels = list(inp.get("cpcb_used", {}).values()) + ([inp["cpcb_label"]] if "cpcb_label" in inp else [])
        if any(ts(x) >= H for x in labels):
            raise LeakageError(f"CPCB label >= target used by {rec['model']}")
        if rec["instance"].startswith("lso:"):
            if station in inp.get("cpcb_used", {}):
                raise LeakageError(f"LSO {station}: held-out station's CPCB used by {rec['model']}")
            for v, g in inp.get("gains", {}).items():
                for a in g.get("anchors", {}) if isinstance(g, dict) else {}:
                    if a in self.meta.index and self.meta.at[a, "ref"] == station:
                        raise LeakageError(f"LSO {station}: anchor {a} paired with the held-out station")

    # --------------------------------------------------------------------------------------------- main
    def run(self):
        lock = open(self._sp(".lock"), "w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit("another P1 run holds the lock; exiting without changes")
        try:
            return self._run()
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN); lock.close()

    def _run(self):
        key = lambda r: (r["target_hour"], r["station"], r["model"], r["instance"])
        self.pred_ledger = L.Ledger(os.path.join(self.out, "predictions"), key)
        self.fault_ledger = L.Ledger(os.path.join(self.out, "faults"), key)
        self.est_ledger = L.Ledger(os.path.join(self.out, "estimates"), key)
        self.elig_ledger = L.Ledger(os.path.join(self.out, "eligibility"), lambda r: (r["day"], r["instance"], r["sensor_id"]))
        self.load_state()
        sched = os.path.join(self.out, "faults", "schedule.json")
        if not os.path.exists(sched):          # the pre-generated schedule, next to the shadow logs it governs
            atomic_write(sched, open(os.path.join(CFG_DIR, "fault_schedule.json")).read())
        self.ingest()
        now = self.now
        # daily refit at the first run at/after 00:30 UTC
        D = (now - pd.Timedelta(minutes=self.rc["refit_after_utc_minutes"])).floor("D")
        refitted = False
        if D.strftime("%Y-%m-%d") not in self.gains and len(self.X.columns):
            self.refit(D); refitted = True
        # targets
        start = self.state.get("first_target_hour")
        if start is None:
            env = os.environ.get("P1_START_HOUR")
            start = iso(ts(env)) if env else iso(now.floor("h"))
            self.state["first_target_hour"] = start
        lower = max(ts(start), now.floor("h") - pd.Timedelta(hours=self.rc["max_catchup_hours"]))
        lc_avail = set(self.X.index[self.X.notna().any(axis=1)] + pd.Timedelta(hours=1)) if len(self.X.columns) else set()
        hours = pd.date_range(lower, now.floor("h"), freq="h") if lower <= now.floor("h") else []
        base_m, lc_m = self.rc["targets"]["baseline_models"], self.rc["targets"]["lowcost_models"]
        st = self.rc["stations"]
        k = lambda H, s, m: (iso(H), s, m, "at_station" if m == "M0" else f"lso:{s}")
        targets = []
        written = 0; wf = 0; we = 0
        meta_fields = {"predicted_at": iso(now), "data_cut": iso(now), "protocol_commit": self.commit, "config_sha256": self.config_sha,
                       "code_sha256": self.code_sha, "eligibility_version": V.VERSION, "runner_version": self.rc["runner_version"],
                       "schema": "p1-prediction-1"}
        fname = now.strftime("%Y-%m-%d") + ".ndjson"
        for H in hours:
            need_base = any(k(H, s, m) not in self.pred_ledger.keys for s in st for m in base_m)
            need_e = any((iso(H), s, "E", "operational_fallback") not in self.est_ledger.keys for s in st)
            lc_ready = H in lc_avail or now >= H + pd.Timedelta(hours=self.rc["lc_wait_hours"])
            need_lc = lc_ready and any(k(H, s, m) not in self.pred_ledger.keys for s in st for m in lc_m)
            if not (need_base or need_lc or need_e):
                continue
            targets.append(H)
            stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            allrecs = [dict(r, **meta_fields, written_at=stamp) for r in self.predict_target(H)]
            issue = [r for r in allrecs if r["model"] in base_m or (lc_ready and r["model"] in lc_m)]
            written += self.pred_ledger.append(fname, issue)
            if need_e:
                committed = [r for r in issue if self.pred_ledger.keys and (r["target_hour"], r["station"], r["model"], r["instance"]) in self.pred_ledger.keys]
                src = self.sources(H)
                erecs = [dict(self.build_E(H, s, committed, src), **dict(meta_fields, schema="p1-estimate-E-1"), written_at=stamp) for s in st]
                for e in erecs:
                    if e["inputs_max_stored_at"] is not None and ts(e["inputs_max_stored_at"]) > now:
                        raise LeakageError(f"E {e['target_hour']} {e['station']}: input stored after predicted_at")
                we += self.est_ledger.append(fname, erecs)
            if not lc_ready:
                continue
            w = self.fault_week(H)
            if w and self.gains.get(H.floor("D").strftime("%Y-%m-%d"), {}).get("fault", {}).get("anchor"):
                fr = self.gains[H.floor("D").strftime("%Y-%m-%d")]["fault"]
                Xf = self.inject(self.X, fr["anchor"], w)
                frecs = [dict(r, **meta_fields, fault={"iso_week": fr["iso_week"], "fault": fr["fault"], "anchor": fr["anchor"], "seed": fr["seed"]},
                              written_at=_dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
                         for r in self.predict_target(H, Xover=Xf, fault=True)]
                wf += self.fault_ledger.append(f"{fr['iso_week']}.ndjson", frecs)
            self.state["last_predicted_hour"] = max(self.state.get("last_predicted_hour") or iso(H), iso(H))
        self.state["last_run_now"] = iso(now)
        self.state["runs"] = self.state.get("runs", 0) + 1
        self.save_state()
        summary = {"now": iso(now), "targets": [iso(t) for t in targets], "lines_written": written, "fault_lines_written": wf,
                   "estimate_lines_written": we,
                   "refitted": refitted, "input": self.input_stats, "excluded_rows": self.excluded_rows,
                   "chain_head": self.pred_ledger.head, "config_sha256": self.config_sha, "protocol_commit": self.commit}
        with open(os.path.join(self.out, "runs", now.strftime("%Y-%m") + ".log"), "a") as fh:
            fh.write(json.dumps(summary) + "\n")
        return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--in", dest="in_dir", required=True)
    ap.add_argument("--out", dest="out_dir", required=True)
    a = ap.parse_args(argv)
    s = Runner(a.in_dir, a.out_dir).run()
    print(json.dumps({k: s[k] for k in ("now", "lines_written", "fault_lines_written", "refitted")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
