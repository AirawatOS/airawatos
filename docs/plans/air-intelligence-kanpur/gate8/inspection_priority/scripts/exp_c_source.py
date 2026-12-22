"""(c) Pollution-source investigation: where to send a team to look for a local source.

No real source labels exist, so synthetic episodic local plumes are added to the real residual field, together with
instrument-fault distractors (a sensor fault looks like a local excess in one sensor). Methods rank candidate
locations; a hit is a top-ranked location within max(1 km, plume radius) of the true source."""
import sys
import time
import warnings

import numpy as np
import pandas as pd

import common as C

warnings.filterwarnings("ignore", category=RuntimeWarning)
P = C.CFG["c_source"]
SEED = C.CFG["seed"]
FAST = "--fast" in sys.argv
UTC_EVENING = (13, 18)  # UTC label hours ~ 18:30-23:30 IST; the plume is defined on UTC labels (no re-binning)


def setup():
    d = C.load()
    R, nm = C.residuals(d["OKV"], d["meta"])
    meta = d["meta"]
    cells = C.cells()
    cap = np.quantile(cells.exposure_proxy[cells.exposure_proxy > 0], 0.99)
    meta = meta.copy()
    meta["exposure_proxy"] = np.minimum(C.ward_density_proxy(meta.lat.values, meta.lon.values), cap)
    return d, R, meta, cells


def sensor_stats(Rw, Rb):
    """Per-sensor evidence from window residuals Rw against baseline Rb (both hours x sensors)."""
    ex = Rw.mean() - Rb.mean()
    sd = Rw.std() / np.sqrt(Rw.notna().sum().clip(lower=1) / 24)  # daily-block standard error
    z = ex / sd
    daily = Rw.groupby(Rw.index.floor("D")).mean() - Rb.mean()
    persist = (daily > 0.1).mean()
    hod = Rw.groupby(Rw.index.hour).mean() - Rb.groupby(Rb.index.hour).mean()
    tstruct = hod.std()  # time-of-day structure of the excess (a gain fault raises every hour equally)
    noise = np.log(Rw.diff().std() / Rb.diff().std())
    return pd.DataFrame({"excess": ex, "z": z, "persist": persist, "tstruct": tstruct, "noise": noise})


def nms_top(xs, ys, score, k=3, sep=2.0):
    order = np.argsort(-score)
    out = []
    for i in order:
        if all(np.hypot(xs[i] - xs[j], ys[i] - ys[j]) >= sep for j in out):
            out.append(i)
        if len(out) == k:
            break
    return out


def pct(x):
    return pd.Series(np.asarray(x, float)).rank(pct=True).fillna(0).values


def rank_methods(st, meta_s, cells, rng):
    xs, ys = meta_s.x.values, meta_s.y.values
    out = {}
    out["random_site"] = [(xs[i], ys[i]) for i in rng.choice(len(xs), 3, replace=False)]
    i = nms_top(xs, ys, st.excess.fillna(-9).values)
    out["rule_max_excess"] = [(xs[j], ys[j]) for j in i]
    health_ok = 1 - pct(st.noise.fillna(0).values)  # noisier than usual -> instrument suspicion
    sc = 0.4 * pct(st.excess.values) + 0.2 * pct(st.persist.values) + 0.2 * pct(st.tstruct.values) + 0.1 * health_ok + 0.1 * pct(meta_s.exposure_proxy.values)
    i = nms_top(xs, ys, sc)
    out["mcda"] = [(xs[j], ys[j]) for j in i]
    # matched filter over cells: kernel-weighted z of sensors, needs agreement of >1 sensor to beat a single outlier;
    # each sensor's contribution is capped (|z| <= 3) and down-weighted when it has no time-of-day structure
    z = np.clip(st.z.fillna(0).values, -3, 3) * (0.5 + 0.5 * pct(st.tstruct.values))
    D = C.dist_matrix(cells.x.values, cells.y.values, xs, ys)
    K = np.exp(-0.5 * (D / 1.5) ** 2)
    msc = (K * z[None, :]).sum(axis=1) / np.sqrt((K ** 2).sum(axis=1) + 0.25)
    i = nms_top(cells.x.values, cells.y.values, msc)
    out["matched_filter"] = [(cells.x.values[j], cells.y.values[j]) for j in i]
    return out


def main():
    t0 = time.time()
    rng = np.random.default_rng(SEED + 3)
    d, R, meta, cells = setup()
    starts = pd.date_range("2026-10-12", "2026-12-06", freq="D", tz="UTC")
    aoi_cells = cells.reset_index(drop=True)
    reps = 40 if FAST else P["n_replicates"]
    rows = []
    for r in range(reps):
        st0 = starts[rng.integers(len(starts))]
        win = R.index[(R.index >= st0) & (R.index < st0 + pd.Timedelta(days=14))]
        bas = R.index[(R.index >= st0 - pd.Timedelta(days=21)) & (R.index < st0)]
        el = C.eligible_proxy(d["OKV"], R, st0, meta)
        ids = [s for s in meta.index if R.loc[win, s].notna().sum() >= 96 and R.loc[bas, s].notna().sum() >= 96]
        ms = meta.loc[ids]
        Rw = R.loc[win, ids].copy()
        Rb = R.loc[bas, ids]
        null = r % 4 == 0  # one replicate in four has no plume (null runs)
        src = aoi_cells.iloc[rng.integers(len(aoi_cells))]
        rad = float(rng.uniform(*P["plume_radius_km"]))
        amp = float(rng.uniform(*P["plume_amplitude_log"]))
        dd = np.hypot(ms.x.values - src.x, ms.y.values - src.y)
        if not null:
            hours = Rw.index.hour
            days = Rw.index.floor("D")
            on_days = set(pd.Index(days.unique())[rng.random(len(days.unique())) < 0.7])
            mask = ((hours >= UTC_EVENING[0]) & (hours < UTC_EVENING[1]) & days.isin(on_days))
            add = amp * np.exp(-0.5 * (dd / rad) ** 2)
            Rw = Rw + np.where(mask[:, None], add[None, :], 0.0)
        # distractors: instrument faults over the whole window
        dis = rng.choice(len(ids), P["distractor_faults"], replace=False)
        for j in dis:
            t = rng.integers(3)
            col = Rw.iloc[:, j].values.copy()
            if t == 0:
                col += np.log(rng.choice([1.6, 0.6]))
            elif t == 1:
                col += rng.normal(0, 0.5, len(col))
            else:
                col += np.log(1.03) * np.arange(len(col)) / 24
            Rw.iloc[:, j] = col
        st = sensor_stats(Rw, Rb)
        tops = rank_methods(st, ms, aoi_cells, rng)
        detectable = (not null) and bool((dd <= rad).any())
        tol = max(1.0, rad)
        for mname, locs in tops.items():
            dsrc = [np.hypot(x - src.x, y - src.y) for x, y in locs]
            ddis = [np.min(np.hypot(ms.x.values[dis] - x, ms.y.values[dis] - y)) for x, y in locs]
            rows.append({"rep": r, "method": mname, "null": null, "detectable": detectable, "radius": rad, "amp": amp,
                         "n_sensors_in_radius": int((dd <= rad).sum()),
                         "hit1": (not null) and dsrc[0] <= tol, "hit3": (not null) and min(dsrc) <= tol,
                         "top1_is_distractor": ddis[0] <= 0.5, "top3_has_distractor": min(ddis) <= 0.5})
    df = pd.DataFrame(rows)
    df.to_csv(f"{C.RES}/c_source_rows.csv", index=False)
    pos = df[~df.null]
    det = pos[pos.detectable]
    out = {"seed": SEED + 3, "reps": reps, "share_plumes_detectable": float(pos.groupby("rep").detectable.first().mean()),
           "hit1_detectable": det.groupby("method").hit1.mean().round(3).to_dict(),
           "hit3_detectable": det.groupby("method").hit3.mean().round(3).to_dict(),
           "hit3_all_plumes": pos.groupby("method").hit3.mean().round(3).to_dict(),
           "top1_is_distractor_plume_runs": pos.groupby("method").top1_is_distractor.mean().round(3).to_dict(),
           "top1_is_distractor_null_runs": df[df.null].groupby("method").top1_is_distractor.mean().round(3).to_dict(),
           "hit3_detectable_by_sensors_in_radius": det.assign(nb=np.minimum(det.n_sensors_in_radius, 3)).groupby(["method", "nb"]).hit3.mean().round(3).unstack().to_dict()}
    # real data, no injection: current hypotheses for 6-19 Dec (offline list, not established, not routed)
    st0 = pd.Timestamp("2026-12-06", tz="UTC")
    win = R.index[(R.index >= st0) & (R.index < st0 + pd.Timedelta(days=14))]
    bas = R.index[(R.index >= st0 - pd.Timedelta(days=21)) & (R.index < st0)]
    ids = [s for s in meta.index if R.loc[win, s].notna().sum() >= 96 and R.loc[bas, s].notna().sum() >= 96]
    st = sensor_stats(R.loc[win, ids], R.loc[bas, ids])
    ms = meta.loc[ids]
    z = np.clip(st.z.fillna(0).values, -3, 3) * (0.5 + 0.5 * pct(st.tstruct.values))
    D = C.dist_matrix(aoi_cells.x.values, aoi_cells.y.values, ms.x.values, ms.y.values)
    K = np.exp(-0.5 * (D / 1.5) ** 2)
    msc = (K * z[None, :]).sum(axis=1) / np.sqrt((K ** 2).sum(axis=1) + 0.25)
    top = nms_top(aoi_cells.x.values, aoi_cells.y.values, msc, k=5)
    lst = []
    for i in top:
        near = np.argsort(D[i])[:3]
        lst.append({"cell": aoi_cells.cell[i], "lat": round(aoi_cells.lat[i], 4), "lon": round(aoi_cells.lon[i], 4), "score": round(float(msc[i]), 2),
                    "supporting_sensors": [{"sensor": ids[j], "km": round(float(D[i, j]), 2), "excess_log": round(float(st.excess.iloc[j]), 3),
                                            "z": round(float(st.z.iloc[j]), 2)} for j in near],
                    "note": "hypothesis for investigation; low-cost excess vs own 21-day baseline; instrument change not excluded"})
    out["real_data_hypotheses_2026-12-06_to_19"] = lst
    out["runtime_s"] = round(time.time() - t0)
    C.save_json(out, "c_source_results.json")
    print(out)


if __name__ == "__main__":
    main()
