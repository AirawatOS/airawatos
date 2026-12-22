"""(b) independent pollution measurement where the map is least trustworthy, and (d) reference placement.

(b1) Which score finds the locations where the M8 map is most wrong? Leave-sensor-out on real weeks.
(b2) Does a temporary measurement at the chosen sites reduce map error ELSEWHERE? Hidden-sensor experiment.
(d1) Fixed reference placement under four objectives, cross-evaluated (model-based).
(d2) Stability of the placement when L is re-fitted week by week; (d3) b2 with a 4-week horizon."""
import sys
import time
import warnings

import numpy as np
import pandas as pd
from scipy.optimize import curve_fit
from scipy.stats import spearmanr

import common as C

warnings.filterwarnings("ignore", category=RuntimeWarning)
B = C.CFG["b_map"]
SEED = C.CFG["seed"]
FAST = "--fast" in sys.argv


def setup():
    d = C.load()
    R, nm = C.residuals(d["OKV"], d["meta"])
    meta = d["meta"].copy()
    meta["site"] = meta.colocation_group.fillna(meta.location_key)
    cells = C.cells()
    cap = np.quantile(cells.exposure_proxy[cells.exposure_proxy > 0], 0.99)
    cells["w_exp"] = np.minimum(cells.exposure_proxy, cap)
    meta["exposure_proxy"] = np.minimum(C.ward_density_proxy(meta.lat.values, meta.lon.values), cap)
    mondays = pd.date_range("2026-10-05", "2026-12-14", freq="7D", tz="UTC")
    return d, R, nm, meta, cells, mondays


def week_hours(R, m, nweeks=1):
    return R.index[(R.index >= m) & (R.index < m + pd.Timedelta(days=7 * nweeks))]


def loso_errors(R, meta, obs_ids, tgt_ids, hrs):
    """M8 residual prediction at each target from obs_ids (excluding the target's own site). Returns hours x tgt errors."""
    E = np.full((len(hrs), len(tgt_ids)), np.nan)
    Rw = R.loc[hrs]
    for i, s in enumerate(tgt_ids):
        o = [x for x in obs_ids if meta.at[x, "site"] != meta.at[s, "site"]]
        p = C.m8_residual(Rw[o].values, meta.loc[o, "x"].values, meta.loc[o, "y"].values,
                          meta.loc[[s], "x"].values, meta.loc[[s], "y"].values)[:, 0]
        E[:, i] = Rw[s].values - p
    return E


def pct(x):
    return pd.Series(x).rank(pct=True).values


# ---------------- (b1) ----------------
def b1(d, R, nm, meta, cells, mondays, rng):
    rows = []
    prev = {}
    bins = [0, 1, 2, 4, 8, 99]
    prev_cal = None
    for m in mondays:
        hrs = week_hours(R, m)
        el = C.eligible_proxy(d["OKV"], R, m, meta)
        okw = R.loc[hrs].notna().sum()
        S = [s for s in meta.index if el.get(s, False) and okw[s] >= 72]
        T = [s for s in S if meta.at[s, "in_aoi"]]
        E = loso_errors(R, meta, S, T, hrs)
        err = np.nanmedian(np.abs(E), axis=0)
        bias = np.nanmedian(E, axis=0)
        # predictors (no use of the target's own data, except past_error)
        dist, gsd, sev, w80, cov80 = [], [], [], [], []
        for i, s in enumerate(T):
            o = [x for x in S if meta.at[x, "site"] != meta.at[s, "site"]]
            dd = np.hypot(meta.loc[o, "x"] - meta.at[s, "x"], meta.loc[o, "y"] - meta.at[s, "y"])
            dist.append(dd.min())
            gsd.append(np.sqrt(C.gp_post_var((meta.loc[o, "x"].values, meta.loc[o, "y"].values), C.lowcost_noise(len(o)),
                                             (np.array([meta.at[s, "x"]]), np.array([meta.at[s, "y"]])))[0]))
            # severity: previous week's neighbour-based level estimate at the site (regional median x exp(M8 residual))
            ph = week_hours(R, m - pd.Timedelta(days=7))
            net = meta.at[s, "network"]
            p = C.m8_residual(R.loc[ph, o].values, meta.loc[o, "x"].values, meta.loc[o, "y"].values,
                              np.array([meta.at[s, "x"]]), np.array([meta.at[s, "y"]]))[:, 0]
            sev.append(np.nanmean(np.exp(nm.loc[ph, net].values + p)))
        dist = np.array(dist)
        # Mondrian split-conformal by distance bin from the PREVIOUS week's errors (P1 quantile rule)
        b_now = np.digitize(dist, bins) - 1
        if prev_cal is not None:
            for i in range(len(T)):
                q = prev_cal.get(b_now[i]) or prev_cal.get("all")
                w80.append(q[1] - q[0])
                e = E[:, i]
                e = e[np.isfinite(e)]
                cov80.append(np.mean((e >= q[0]) & (e <= q[1])) if len(e) else np.nan)
        else:
            w80 = [np.nan] * len(T)
            cov80 = [np.nan] * len(T)
        cal = {}
        for b in range(len(bins) - 1):
            sel = b_now == b
            if sel.sum() >= 3:
                cal[b] = C.conformal_q(E[:, sel].ravel())
        cal["all"] = C.conformal_q(E.ravel())
        prev_cal = cal
        for i, s in enumerate(T):
            rows.append({"week": m.strftime("%Y-%m-%d"), "sensor": s, "err": err[i], "bias": bias[i], "dist": dist[i], "gp_sd": gsd[i],
                         "severity": sev[i], "exposure": meta.at[s, "exposure_proxy"], "conf_w80": w80[i], "conf_cov80": cov80[i],
                         "past_error": prev.get(s, np.nan), "anchor": bool(meta.at[s, "anchor"])})
        prev = dict(zip(T, err))
    df = pd.DataFrame(rows)
    out = {"n_rows": len(df), "weeks": int(df.week.nunique()), "median_abs_log_err": float(df.err.median())}
    preds = ["dist", "gp_sd", "conf_w80", "severity", "exposure", "past_error", "mcda", "random"]
    res = {p: {"spearman": [], "capture10": []} for p in preds}
    for w, g in df.groupby("week"):
        g = g.copy()
        g["mcda"] = 0.5 * pct(g.gp_sd) + 0.3 * pct(g.severity) + 0.2 * pct(g.exposure)
        g["random"] = rng.random(len(g))
        oracle = g.err.nlargest(10).mean()
        base = g.err.mean()
        for p in preds:
            if g[p].notna().sum() < 10:
                continue
            gg = g.dropna(subset=[p])
            res[p]["spearman"].append(spearmanr(gg[p], gg.err).statistic)
            top = gg.nlargest(10, p).err.mean()
            res[p]["capture10"].append((top - base) / (oracle - base))
    out["predictors"] = {p: {"spearman_median": float(np.nanmedian(v["spearman"])), "spearman_iqr": np.nanquantile(v["spearman"], [.25, .75]).tolist(),
                             "capture10_mean": float(np.nanmean(v["capture10"])), "weeks": len(v["spearman"])} for p, v in res.items()}
    out["conformal_coverage80_mean"] = float(df.conf_cov80.mean())
    out["conformal_width80_by_distance_bin"] = df.dropna(subset=["conf_w80"]).groupby(pd.cut(df.dist, bins)).conf_w80.median().round(3).astype(str).to_dict()
    out["error_by_distance_bin"] = df.groupby(pd.cut(df.dist, bins)).err.median().round(3).astype(str).to_dict()
    out["bias_share_of_error"] = float((df.bias.abs() / df.err).median())
    out["past_error_vs_err_spearman_pooled"] = float(spearmanr(df.past_error, df.err, nan_policy="omit").statistic)
    df.to_csv(f"{C.RES}/b1_loso_week_rows.csv", index=False)
    return out, df


# ---------------- (b2)/(d3) ----------------
def greedy_gp(cand, O, cells, k, weights=None, noise="lowcost"):
    tx, ty = cells.x.values, cells.y.values
    w = np.ones(len(tx)) if weights is None else weights
    chosen = []
    for _ in range(k):
        best, bv = None, np.inf
        for c in cand:
            if c in chosen:
                continue
            xs = np.concatenate([O[0], [p[0] for p in chosen + [c]]])
            ys = np.concatenate([O[1], [p[1] for p in chosen + [c]]])
            nz = np.concatenate([O[2], (C.lowcost_noise if noise == "lowcost" else C.ref_noise)(len(chosen) + 1)])
            v = np.average(C.gp_post_var((xs, ys), nz, (tx, ty)), weights=w)
            if v < bv:
                best, bv = c, v
        chosen.append(best)
    return chosen


def b2(d, R, nm, meta, cells, mondays, rng, nweeks=1, reps=None):
    reps = reps or (20 if FAST else B["n_replicates"])
    # coarse cell grid for speed (every 4th cell) for GP objectives
    cg = cells.iloc[::4].reset_index(drop=True)
    wexp = np.where(cg.w_exp > 0, cg.w_exp, 0.02)
    strategies = ["random", "rule_farthest", "gp_uniform", "gp_exposure", "mcda_top", "oracle_greedy"]
    rows = []
    usable = mondays[: len(mondays) - (nweeks - 1)]
    for r in range(reps):
        m = usable[rng.integers(len(usable))]
        hrs = week_hours(R, m, nweeks)
        el = C.eligible_proxy(d["OKV"], R, m, meta)
        okw = R.loc[hrs].notna().sum()
        S = [s for s in meta.index if el.get(s, False) and okw[s] >= 72 * nweeks]
        sites = sorted({meta.at[s, "site"] for s in S if meta.at[s, "in_aoi"]})
        hid_sites = set(rng.choice(sites, size=int(len(sites) * B["hidden_fraction"]), replace=False))
        H = [s for s in S if meta.at[s, "site"] in hid_sites]
        # one candidate per site (first sensor), the rest of the site stays hidden with it
        cand_ids = list(pd.Series(H, index=[meta.at[s, "site"] for s in H]).groupby(level=0).first().values)
        O = [s for s in S if s not in H]
        Oxy = (meta.loc[O, "x"].values, meta.loc[O, "y"].values, C.lowcost_noise(len(O)))
        E0 = None
        # targets: hidden sensors, evaluated without and with the added sites
        k = B["k_added"]
        picks = {}
        cxy = [(meta.at[c, "x"], meta.at[c, "y"], c) for c in cand_ids]
        picks["random"] = list(rng.choice(cand_ids, size=k, replace=False))
        ch = []
        for _ in range(k):
            px = np.concatenate([Oxy[0], meta.loc[ch, "x"].values]) if ch else Oxy[0]
            py = np.concatenate([Oxy[1], meta.loc[ch, "y"].values]) if ch else Oxy[1]
            dd = [np.hypot(px - meta.at[c, "x"], py - meta.at[c, "y"]).min() if c not in ch else -1 for c in cand_ids]
            ch.append(cand_ids[int(np.argmax(dd))])
        picks["rule_farthest"] = ch
        cpts = [(meta.at[c, "x"], meta.at[c, "y"]) for c in cand_ids]
        g = greedy_gp(cpts, Oxy, cg, k)
        picks["gp_uniform"] = [cand_ids[cpts.index(p)] for p in g]
        g = greedy_gp(cpts, Oxy, cg, k, weights=wexp)
        picks["gp_exposure"] = [cand_ids[cpts.index(p)] for p in g]
        # mcda: distance + previous-week severity estimate + exposure, no diversity term
        dist = np.array([np.hypot(Oxy[0] - meta.at[c, "x"], Oxy[1] - meta.at[c, "y"]).min() for c in cand_ids])
        lvl = np.array([np.nanmean(np.exp(nm.loc[week_hours(R, m - pd.Timedelta(days=7)), meta.at[c, "network"]])) for c in cand_ids])
        ex = meta.loc[cand_ids, "exposure_proxy"].values
        sc = 0.5 * pct(dist) + 0.3 * pct(lvl + rng.random(len(lvl)) * 1e-6) + 0.2 * pct(ex + rng.random(len(ex)) * 1e-6)
        picks["mcda_top"] = [cand_ids[i] for i in np.argsort(-sc)[:k]]

        def map_err(added):
            obs = O + added
            added_sites = {meta.at[a, "site"] for a in added}
            T = [s for s in H if meta.at[s, "site"] not in added_sites]
            E = loso_errors(R, meta, obs, T, hrs)
            return pd.Series(np.sqrt(np.nanmean(E ** 2, axis=0)), index=T)

        base = map_err([])
        # oracle greedy on realized error (upper bound), over a random subset of candidates for speed
        ch = []
        pool = list(rng.choice(cand_ids, size=min(12, len(cand_ids)), replace=False))
        for _ in range(k):
            best, bv = None, np.inf
            for c in pool:
                if c in ch:
                    continue
                e = map_err(ch + [c])
                v = (e ** 2).mean() - (base.reindex(e.index) ** 2).mean()  # change on the same targets
                if v < bv:
                    best, bv = c, v
            ch.append(best)
        picks["oracle_greedy"] = ch
        for sname in strategies:
            e = map_err(picks[sname])
            T = e.index
            b = base.reindex(T)
            # predicted GP variance reduction at the same targets
            tx, ty = meta.loc[T, "x"].values, meta.loc[T, "y"].values
            nug = C.CFG["covariance_C8"]["lowcost_nugget"]  # the targets are noisy low-cost sensors
            v0 = C.gp_post_var(Oxy[:2], Oxy[2], (tx, ty)) + nug
            ax = np.concatenate([Oxy[0], meta.loc[picks[sname], "x"].values])
            ay = np.concatenate([Oxy[1], meta.loc[picks[sname], "y"].values])
            v1 = C.gp_post_var((ax, ay), C.lowcost_noise(len(ax)), (tx, ty)) + nug
            near = np.array([np.hypot(meta.loc[picks[sname], "x"].values - meta.at[t, "x"], meta.loc[picks[sname], "y"].values - meta.at[t, "y"]).min() for t in T])
            rows.append({"rep": r, "week": m.strftime("%Y-%m-%d"), "strategy": sname, "n_targets": len(T),
                         "mse_before": float((b ** 2).mean()), "mse_after": float((e ** 2).mean()),
                         "mse_red_pct": float(100 * (1 - (e ** 2).mean() / (b ** 2).mean())),
                         "mse_red_pct_within3km": float(100 * (1 - (e[near <= 3] ** 2).mean() / (b[near <= 3] ** 2).mean())) if (near <= 3).any() else np.nan,
                         "gp_var_red_pct": float(100 * (1 - v1.mean() / v0.mean())),
                         "mean_dist_to_obs_km": float(np.mean([np.hypot(Oxy[0] - meta.at[c, "x"], Oxy[1] - meta.at[c, "y"]).min() for c in picks[sname]]))})
        if r % 10 == 0:
            print("b2", nweeks, r, flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(f"{C.RES}/b2_hidden_sensor_rows_{nweeks}w.csv", index=False)
    piv = df.pivot_table(index="rep", columns="strategy", values="mse_red_pct")
    out = {"reps": reps, "horizon_weeks": nweeks, "k_added": B["k_added"],
           "mse_reduction_pct_mean": df.groupby("strategy").mse_red_pct.mean().round(3).to_dict(),
           "mse_reduction_pct_within3km_mean": df.groupby("strategy").mse_red_pct_within3km.mean().round(3).to_dict(),
           "gp_predicted_var_reduction_pct_mean": df.groupby("strategy").gp_var_red_pct.mean().round(3).to_dict(),
           "mean_dist_to_obs_km": df.groupby("strategy").mean_dist_to_obs_km.mean().round(2).to_dict(),
           "baseline_rmse_log": float(np.sqrt(df[df.strategy == "random"].mse_before).mean())}
    rr = np.random.default_rng(SEED)
    out["paired_vs_random_ci95"] = {}
    for s in piv.columns:
        dlt = (piv[s] - piv["random"]).dropna().values
        bs = [rr.choice(dlt, len(dlt)).mean() for _ in range(2000)]
        out["paired_vs_random_ci95"][s] = [round(float(np.mean(dlt)), 3), round(float(np.quantile(bs, .025)), 3), round(float(np.quantile(bs, .975)), 3)]
    return out, df


# ---------------- (d1)/(d2) ----------------
def fit_L(R, meta, hrs):
    Rw = R.loc[hrs]
    A = Rw - Rw.median()
    rows = []
    for n in C.LC:
        ids = [s for s in meta.index[meta.network == n] if A[s].notna().sum() >= 72]
        X = A[ids]
        Cm = X.corr(min_periods=48).values
        D = C.dist_matrix(meta.loc[ids, "x"], meta.loc[ids, "y"], meta.loc[ids, "x"], meta.loc[ids, "y"])
        iu = np.triu_indices(len(ids), 1)
        rows.append(pd.DataFrame({"d": D[iu], "rho": Cm[iu]}))
    P = pd.concat(rows).dropna()
    P = P[(P.d >= 1) & (P.d <= 25)]
    bins = np.array([1, 2, 3, 5, 7.5, 10, 15, 20, 25])
    g = P.groupby(pd.cut(P.d, bins)).agg(d=("d", "mean"), rho=("rho", "mean"), n=("rho", "size")).dropna()
    try:
        p, _ = curve_fit(lambda h, a, L, b: a * np.exp(-h / L) + b, g.d, g.rho, p0=[0.3, 9, 0], sigma=1 / np.sqrt(g.n),
                         bounds=([0, 0.5, -0.2], [1, 100, 0.3]))
        return float(p[1])
    except Exception:
        return np.nan


def place(cells, O, k, objective, cov_ids_xy, wexp, L=None):
    tx, ty = cells.x.values, cells.y.values
    cand = list(range(len(cells)))
    chosen = []
    cx, cy = cov_ids_xy
    for _ in range(k):
        best, bv = None, -np.inf
        cur_v = None
        for c in cand:
            if c in chosen:
                continue
            xs = np.concatenate([O[0], tx[chosen + [c]]])
            ys = np.concatenate([O[1], ty[chosen + [c]]])
            nz = np.concatenate([O[2], C.ref_noise(len(chosen) + 1)])
            if objective in ("uniform", "exposure", "mcda"):
                v = C.gp_post_var((xs, ys), nz, (tx, ty), L)
            if objective == "uniform":
                val = -v.mean()
            elif objective == "exposure":
                val = -np.average(v, weights=wexp)
            elif objective == "coverage":
                refx, refy = tx[chosen + [c]], ty[chosen + [c]]
                cov = (C.dist_matrix(cx, cy, refx, refy).min(axis=1) <= 2).sum()
                val = cov + 1e-3 * np.hypot(tx[c], ty[c]) * 0
            elif objective == "mcda":
                refx, refy = tx[chosen + [c]], ty[chosen + [c]]
                cov = (C.dist_matrix(cx, cy, refx, refy).min(axis=1) <= 2).sum() / len(cx)
                val = 0.5 * (-v.mean() / 0.15) + 0.3 * cov + 0.2 * (-np.average(v, weights=wexp) / 0.15)
            if val > bv:
                best, bv = c, val
        chosen.append(best)
    return chosen


def eval_place(cells, O, chosen, cov_xy, wexp, L=None):
    tx, ty = cells.x.values, cells.y.values
    xs = np.concatenate([O[0], tx[chosen]])
    ys = np.concatenate([O[1], ty[chosen]])
    # structured residual only (micro-scale excluded), comparable with C8 section 2
    v = C.gp_post_var((xs, ys), np.concatenate([O[2], C.ref_noise(len(chosen))]), (tx, ty), L, micro=False)
    cx, cy = cov_xy
    cov = int((C.dist_matrix(cx, cy, tx[chosen], ty[chosen]).min(axis=1) <= 2).sum()) if chosen else 0
    return {"mean_sd": float(np.sqrt(v).mean()), "exposure_weighted_sd": float(np.sqrt(np.average(v, weights=wexp))),
            "p90_sd": float(np.quantile(np.sqrt(v), 0.9)), "new_coverage_2km": cov}


def d12(d, R, meta, cells, mondays, rng):
    cg = cells.iloc[::3].reset_index(drop=True)
    wexp = np.where(cg.w_exp > 0, cg.w_exp, 0.02)
    ref = d["ref"]
    # eligible in >= half of the test weeks -> calibration-coverage population and low-cost observation set
    elig = pd.DataFrame({m: C.eligible_proxy(d["OKV"], R, m, meta) for m in mondays}).mean(axis=1)
    lc = meta[elig.reindex(meta.index).fillna(0) >= 0.5]
    lc_far = lc[lc.nearest_ref_km > 2]
    cov_xy = (lc_far.x.values, lc_far.y.values)
    out = {"n_lowcost_eligible": len(lc), "n_without_ref_within_2km": len(lc_far)}
    for obs_name in ("refs_only", "refs_plus_lowcost"):
        if obs_name == "refs_only":
            O = (ref.x.values, ref.y.values, C.ref_noise(len(ref)))
        else:
            O = (np.concatenate([ref.x.values, lc.x.values]), np.concatenate([ref.y.values, lc.y.values]),
                 np.concatenate([C.ref_noise(len(ref)), C.lowcost_noise(len(lc))]))
        res = {"current": eval_place(cg, O, [], cov_xy, wexp)}
        res["random6_mean"] = {k2: float(np.mean([eval_place(cg, O, list(rng.choice(len(cg), 6, replace=False)), cov_xy, wexp)[k2] for _ in range(50)]))
                               for k2 in ("mean_sd", "exposure_weighted_sd", "p90_sd", "new_coverage_2km")}
        sites = {}
        for obj in ("uniform", "exposure", "coverage", "mcda"):
            ch = place(cg, O, 6 if not FAST else 3, obj, cov_xy, wexp)
            res[f"greedy_{obj}"] = eval_place(cg, O, ch, cov_xy, wexp)
            sites[obj] = [(round(float(cg.lat[c]), 4), round(float(cg.lon[c]), 4)) for c in ch]
        res["sites"] = sites
        out[obs_name] = res
    # (d2) weekly L and placement stability (refs + low-cost, uniform objective, k = 4)
    O = (np.concatenate([ref.x.values, lc.x.values]), np.concatenate([ref.y.values, lc.y.values]),
         np.concatenate([C.ref_noise(len(ref)), C.lowcost_noise(len(lc))]))
    Ls, sets = [], []
    for m in mondays:
        L = fit_L(R, meta, week_hours(R, m))
        Ls.append(L)
        if np.isfinite(L):
            sets.append(place(cg, O, 4 if not FAST else 2, "uniform", cov_xy, wexp, L=L))
    base = place(cg, O, 4 if not FAST else 2, "uniform", cov_xy, wexp, L=9.0)
    md = []
    for s in sets:
        D = C.dist_matrix(cg.x[s], cg.y[s], cg.x[base], cg.y[base])
        md.append(D.min(axis=1).mean())
    loss = []
    for s, L in zip(sets, [x for x in Ls if np.isfinite(x)]):
        a = eval_place(cg, O, base, cov_xy, wexp, L)["mean_sd"]
        b = eval_place(cg, O, s, cov_xy, wexp, L)["mean_sd"]
        loss.append(a - b)
    out["weekly_L_km"] = [round(x, 2) if np.isfinite(x) else None for x in Ls]
    out["placement_shift_vs_L9_mean_nearest_km"] = [round(float(x), 2) for x in md]
    out["sd_penalty_of_L9_sites_under_weekly_L"] = {"median": float(np.median(loss)), "max": float(np.max(loss))}
    out["base_sites_L9"] = [(round(float(cg.lat[c]), 4), round(float(cg.lon[c]), 4)) for c in base]
    return out, cg


def main():
    t0 = time.time()
    rng = np.random.default_rng(SEED)
    d, R, nm, meta, cells, mondays = setup()
    out = {"seed": SEED, "dataset_sha256": C.dataset_refs()}
    out["b1"], df1 = b1(d, R, nm, meta, cells, mondays, rng)
    print("b1", round(time.time() - t0), flush=True)
    out["b2_1week"], df2 = b2(d, R, nm, meta, cells, mondays, rng, 1)
    print("b2", round(time.time() - t0), flush=True)
    out["d3_4weeks"], df3 = b2(d, R, nm, meta, cells, mondays, rng, 4, reps=(10 if FAST else 60))
    print("d3", round(time.time() - t0), flush=True)
    out["d12"], cg = d12(d, R, meta, cells, mondays, rng)
    out["runtime_s"] = round(time.time() - t0)
    C.save_json(out, "bd_map_results.json")
    print("done", out["runtime_s"])


if __name__ == "__main__":
    main()
