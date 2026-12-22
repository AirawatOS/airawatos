"""(a) Sensor inspection & maintenance: synthetic faults injected into the real Kanpur series; daily k-visit policies.

Value function: fault-days avoided = faults found early (time-to-detection) per visit spent.
Policies: random, round-robin, rule tiers, C8 MCDA, extended MCDA, learned fault probability (expected finds),
entropy (expected information gain), budget route (40 km/day), blind mix (cases + random controls).
Also: MCDA weight sensitivity, feedback-bias (selective labels) experiment, real-data weekly rank stability."""
import json
import sys
import time
import warnings

import numpy as np
import pandas as pd
from scipy.stats import kendalltau
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

import common as C
import health_features as HF

A = C.CFG["a_maintenance"]
SEED = C.CFG["seed"]
FAST = "--fast" in sys.argv
warnings.filterwarnings("ignore", category=RuntimeWarning)


# ---------------- faults ----------------
def draw_fault(rng):
    types = list(A["fault_types"])
    t = types[rng.integers(len(types))]
    p = A["fault_types"][t]
    if t in ("gain_step", "offset_siting"):
        return t, float(rng.choice(p["factors"]))
    if t == "gain_drift":
        return t, float(rng.choice(p["pct_per_day"]))
    if t == "timing":
        return t, int(rng.choice(p["shift_h"]))
    if t == "noise":
        return t, float(rng.choice(p["extra_log_sd"]))
    return t, None


def inject(v, t, par, h0, h1, rng):
    """Apply fault to hours [h0, h1) of raw column v (copy)."""
    v = v.copy()
    s = slice(h0, h1)
    if t == "offline":
        v[s] = np.nan
    elif t == "frozen":
        base = v[h0] if np.isfinite(v[h0]) else np.nanmedian(v[max(0, h0 - 48):h0])
        v[s] = np.round(base, 1)
    elif t in ("gain_step", "offset_siting"):
        v[s] = v[s] * par
    elif t == "gain_drift":
        hrs = np.arange(h1 - h0)
        v[s] = v[s] * np.exp(np.log(1 + par / 100) * hrs / 24.0)
    elif t == "timing":
        seg = v[max(0, h0 - par):h1 - par].copy()
        v[s] = seg[-(h1 - h0):] if len(seg) >= h1 - h0 else v[s]
    elif t == "noise":
        v[s] = v[s] * np.exp(rng.normal(0, par, h1 - h0))
    return v


def field_detects(t, par, days_active, rng):
    fd = A["field_detection"]
    if t in fd["physical_always"]:
        return True
    if t in ("gain_step", "offset_siting"):
        return abs(np.log(par)) >= fd["multiplicative_threshold_log"]
    if t == "gain_drift":
        return np.log(1 + par / 100) * days_active >= fd["multiplicative_threshold_log"]
    if t == "timing":
        return rng.random() < fd["timing_detect_prob"]
    if t == "noise":
        return rng.random() < fd["noise_detect_prob"]
    return False


# ---------------- context ----------------
class Ctx:
    def __init__(self):
        d = C.load()
        self.d = d
        self.meta = d["meta"]
        self.E = HF.Engine(d["RAW"], d["meta"], d["OKV"])
        self.n = len(self.E.cols)
        self.x = self.meta.x.values
        self.y = self.meta.y.values
        self.depot = (float(np.mean(self.x)), float(np.mean(self.y)))
        self.base_feat = {}
        self.relevance = self._relevance()
        self.route_cap = A["route"]["max_km_per_day"]

    def _relevance(self):
        """C8 relevance: 0.7 x percentile of the AOI-mean GP variance increase if the sensor is lost + 0.3 x anchor."""
        cells = C.cells()
        tgt = (cells.x.values, cells.y.values)
        full = C.gp_post_var((self.x, self.y), C.lowcost_noise(self.n), tgt).mean()
        loss = []
        for j in range(self.n):
            m = np.arange(self.n) != j
            loss.append(C.gp_post_var((self.x[m], self.y[m]), C.lowcost_noise(self.n - 1), tgt).mean() - full)
        pct = pd.Series(loss).rank(pct=True).values
        return 0.7 * pct + 0.3 * self.meta.anchor.values.astype(float)

    def feat(self, D, modified):
        if D not in self.base_feat:
            self.base_feat[D] = self.E.features(D)
        F = self.base_feat[D]
        if not modified:
            return F
        F = F.copy()
        saved = {j: self.E.agg[j] for j in modified}
        for j, agg in modified.items():
            self.E.agg[j] = agg
        F.loc[list(modified)] = self.E.features(D, list(modified)).values
        for j, agg in saved.items():
            self.E.agg[j] = agg
        return F


# ---------------- policies ----------------
def choose(policy, F, ctx, avail, k, state, rng, model=None, weights=None):
    idx = np.nonzero(avail)[0]
    if len(idx) == 0:
        return []
    if policy == "random":
        return list(rng.choice(idx, size=min(k, len(idx)), replace=False))
    if policy == "round_robin":
        order = state.setdefault("rr", list(rng.permutation(ctx.n)))
        out = []
        pos = state.get("rr_pos", 0)
        tries = 0
        while len(out) < k and tries < ctx.n:
            j = order[pos % ctx.n]
            pos += 1
            tries += 1
            if avail[j]:
                out.append(j)
        state["rr_pos"] = pos
        return out
    if policy == "rule":
        score = HF.rule_tier(F) * 10 + HF.severity_ext(F)
    elif policy == "mcda_c8":
        score = HF.severity_c8(F) * (0.5 + 0.5 * ctx.relevance)
    elif policy in ("mcda_ext", "route_budget"):
        score = HF.severity_ext(F, weights if weights is not None else HF.EXT_W0)
    elif policy in ("learned_p", "blind_mix"):
        score = model.predict_proba(HF.design_matrix(F))[:, 1]
    elif policy == "eig_entropy":
        p = np.clip(model.predict_proba(HF.design_matrix(F))[:, 1], 1e-6, 1 - 1e-6)
        score = -(p * np.log(p) + (1 - p) * np.log(1 - p))
    else:
        raise ValueError(policy)
    score = np.asarray(score, float) + rng.random(ctx.n) * 1e-9
    ranked = [j for j in np.argsort(-score) if avail[j]]
    if policy == "route_budget":
        return route_select(ranked, score, ctx, k)
    if policy == "blind_mix":
        nc = int(round(k * A["control_share_blind"]))
        cases = ranked[: k - nc]
        rest = [j for j in ranked[k - nc:]]
        low = rest[len(rest) // 3:]  # controls drawn from the lower two-thirds (the "eligible-looking" pool)
        ctrl = list(rng.choice(low, size=min(nc, len(low)), replace=False)) if low else []
        return cases + ctrl
    return ranked[:k]


def route_select(ranked, score, ctx, k, cap=None):
    """Prize-collecting greedy: add the sensor with the best score / (1 + added km) until k or the km budget."""
    cap = cap or ctx.route_cap
    pool = ranked[: 4 * k]
    chosen = []
    cur = 0.0
    while len(chosen) < k and pool:
        best, bv, bl = None, -1, None
        for j in pool:
            L = C.tour_km(ctx.x[chosen + [j]], ctx.y[chosen + [j]], ctx.depot) if len(chosen) < 6 else cur + 5
            add = L - cur
            v = score[j] / (1.0 + add)
            if L <= cap and v > bv:
                best, bv, bl = j, v, L
        if best is None:
            break
        chosen.append(best)
        pool.remove(best)
        cur = bl
    return chosen


# ---------------- simulation ----------------
def make_faults(ctx, d0, ndays, rng, rate=0.5, arrival_days=42):
    faults = []
    used = set()
    nar = rng.poisson(rate * arrival_days)
    for _ in range(nar):
        j = int(rng.integers(ctx.n))
        t, par = draw_fault(rng)
        oh = (d0 + int(rng.integers(arrival_days))) * 24 + int(rng.integers(24))
        if j in used or ctx.feat(oh // 24, {}).missing.values[j] > 0.5:
            continue  # a fault can only start in a sensor that is reporting
        used.add(j)
        faults.append({"j": j, "type": t, "par": par, "onset_h": oh, "onset_day": oh // 24, "found_day": None,
                       "nrng": int(rng.integers(1 << 30))})
    return faults


def faulted_column(ctx, f, end_h):
    v0 = ctx.E.RAW0[:, f["j"]]
    return inject(v0, f["type"], f["par"], f["onset_h"], end_h, np.random.default_rng(f["nrng"]))


def simulate(ctx, policy, d0, ndays, seed, model=None, weights=None, k=None, field_model=None):
    rng = np.random.default_rng(seed)
    k = k or A["k_visits_per_day"]
    frng = np.random.default_rng(seed + 1)
    faults = make_faults(ctx, d0, ndays, frng)
    H = len(ctx.E.hours)
    modified = {}
    for f in faults:
        v = faulted_column(ctx, f, H)
        modified[f["j"]] = ctx.E._column_aggregates(f["j"], v)
    byj = {f["j"]: f for f in faults}
    last_visit = np.full(ctx.n, -999)
    state = {}
    log = {"visits": 0, "inj_visits": 0, "real_severe_visits": 0, "km": [], "labels": []}
    F0 = ctx.feat(d0, {})
    known_outage = ((F0.nodata > 0) & (F0.days_since_ok > 7)).values  # remote-ticket queue, same for every policy
    drng = np.random.default_rng(seed + 2)
    for D in range(d0, d0 + ndays):
        F = ctx.feat(D, modified)
        avail = ((D - last_visit) >= A["cooldown_days"]) & ~known_outage
        if field_model is not None:
            mdl = field_model(D, log)
            pol = policy if mdl is not None else "mcda_ext"
        else:
            mdl, pol = model, policy
        picks = choose(pol, F, ctx, avail, k, state, rng, mdl, weights)
        base = ctx.feat(D, {})
        sev_real = HF.severity_ext(base)
        log["km"].append(C.tour_km(ctx.x[picks], ctx.y[picks], ctx.depot) if picks else 0.0)
        X = HF.design_matrix(F.loc[picks]) if picks else None
        for i, j in enumerate(picks):
            last_visit[j] = D
            log["visits"] += 1
            f = byj.get(j)
            active = f is not None and f["found_day"] is None and f["onset_h"] < D * 24
            found = False
            if active:
                log["inj_visits"] += 1
                found = field_detects(f["type"], f["par"], D - f["onset_h"] / 24, drng)
                if found:
                    f["found_day"] = D
                    v = faulted_column(ctx, f, D * 24)  # repaired from the start of day D
                    modified[j] = ctx.E._column_aggregates(j, v)
            elif sev_real[j] >= 0.4:
                log["real_severe_visits"] += 1
            log["labels"].append((D, X[i], int(found)))
    end = d0 + ndays
    res = []
    for f in faults:
        od = f["onset_h"] / 24
        fd = f["found_day"]
        res.append({"type": f["type"], "par": f["par"], "ttd": (fd - od) if fd is not None else np.nan,
                    "fault_days": (fd if fd is not None else end) - od, "found": fd is not None})
    return res, log


def summarise(runs, ndays):
    R = pd.DataFrame([r for rr, _ in runs for r in rr])
    L = [l for _, l in runs]
    ttd_cap = R.ttd.fillna(ndays - 0.0)
    nf = R.found.sum()
    vis = sum(l["visits"] for l in L)
    out = {
        "n_faults": int(len(R)),
        "found_share": float(R.found.mean()),
        "median_ttd_days_found": float(R.ttd.median()),
        "mean_fault_days": float(R.fault_days.mean()),
        "restricted_mean_ttd_capped": float(ttd_cap.mean()),
        "visits_per_injected_find": float(vis / max(nf, 1)),
        "share_visits_on_injected": float(sum(l["inj_visits"] for l in L) / vis),
        "share_visits_on_real_severe": float(sum(l["real_severe_visits"] for l in L) / vis),
        "km_per_day": float(np.mean([x for l in L for x in l["km"]])),
        "by_type_found_share": R.groupby("type").found.mean().round(3).to_dict(),
        "by_type_mean_fault_days": R.groupby("type").fault_days.mean().round(2).to_dict(),
    }
    return out


def train_calibration_model(ctx, seed, d0, ndays, reps=12):
    """Logistic fault-probability model trained on injections in Aug-Sep (separate period and seed)."""
    Xs, ys = [], []
    H = len(ctx.E.hours)
    for r in range(reps):
        rng = np.random.default_rng(seed + 1000 + r)
        faults = make_faults(ctx, d0, ndays, rng, rate=1.0, arrival_days=ndays - 7)
        modified = {f["j"]: ctx.E._column_aggregates(f["j"], faulted_column(ctx, f, H)) for f in faults}
        byj = {f["j"]: f for f in faults}
        for D in range(d0 + 3, d0 + ndays, 2):
            F = ctx.feat(D, modified)
            y = np.array([1 if (j in byj and byj[j]["onset_h"] < D * 24) else 0 for j in range(ctx.n)])
            Xs.append(HF.design_matrix(F))
            ys.append(y)
    X, y = np.vstack(Xs), np.concatenate(ys)
    m = LogisticRegression(max_iter=2000, C=1.0)
    m.fit(X, y)
    return m, {"n": int(len(y)), "pos": int(y.sum()), "train_auc": float(roc_auc_score(y, m.predict_proba(X)[:, 1]))}


def main():
    t0 = time.time()
    ctx = Ctx()
    day0 = ctx.E.days[0]
    dix = lambda s: int((pd.Timestamp(s, tz="UTC") - day0).days)
    cal0, cal1 = dix("2026-08-15"), dix("2026-09-30")
    test0 = dix("2026-10-08")
    ndays = 56
    reps = 12 if FAST else A["n_replicates"]
    model, minfo = train_calibration_model(ctx, SEED, cal0, cal1 - cal0)
    print("model", minfo, time.time() - t0, flush=True)
    # held-out discrimination of the learned model and the hand scores on test-period injections
    out = {"config": {"seed": SEED, "k": A["k_visits_per_day"], "ndays": ndays, "replicates": reps,
                      "fault_rate_per_day": 0.5, "test_start": "2026-10-08"},
           "learned_model": minfo}
    disc = discrimination(ctx, model, test0, ndays)
    out["discrimination_test"] = disc
    print("disc", disc, flush=True)
    policies = ["random", "round_robin", "rule", "mcda_c8", "mcda_ext", "learned_p", "eig_entropy", "route_budget", "blind_mix"]
    res = {}
    per_rep = {}
    for p in policies:
        runs = []
        for r in range(reps):
            runs.append(simulate(ctx, p, test0, ndays, SEED + r, model=model))
        res[p] = summarise(runs, ndays)
        per_rep[p] = [float(np.mean([x["fault_days"] for x in rr])) for rr, _ in runs]
        print(p, json.dumps({k: res[p][k] for k in ["found_share", "median_ttd_days_found", "mean_fault_days", "visits_per_injected_find", "km_per_day"]}), round(time.time() - t0), flush=True)
    for cap in (60.0, 80.0):
        ctx.route_cap = cap
        runs = [simulate(ctx, "route_budget", test0, ndays, SEED + r, model=model) for r in range(reps)]
        res[f"route_budget_{int(cap)}km"] = summarise(runs, ndays)
        per_rep[f"route_budget_{int(cap)}km"] = [float(np.mean([x["fault_days"] for x in rr])) for rr, _ in runs]
    ctx.route_cap = A["route"]["max_km_per_day"]
    policies = list(res)
    out["policies"] = res
    # paired differences in mean fault-days vs random (same faults per replicate seed)
    out["paired_fault_days_vs_random"] = {p: boot_ci(np.array(per_rep[p]) - np.array(per_rep["random"]), SEED) for p in policies}
    out["paired_fault_days_vs_round_robin"] = {p: boot_ci(np.array(per_rep[p]) - np.array(per_rep["round_robin"]), SEED) for p in policies}
    # k sensitivity for the two best simple policies
    out["k_sensitivity"] = {}
    for kk in (2, 5, 10):
        for p in ("round_robin", "mcda_ext", "learned_p"):
            runs = [simulate(ctx, p, test0, ndays, SEED + r, model=model, k=kk) for r in range(max(6, reps // 3))]
            s = summarise(runs, ndays)
            out["k_sensitivity"][f"{p}@k{kk}"] = {k2: s[k2] for k2 in ("found_share", "mean_fault_days", "visits_per_injected_find")}
    print("k sens done", round(time.time() - t0), flush=True)
    # weight sensitivity (Dirichlet around the extended weights)
    wrng = np.random.default_rng(SEED + 7)
    ndraw = 10 if FAST else 40
    wr = []
    base_day = dix("2026-12-14")
    Fb = ctx.feat(base_day, {})
    base_rank = HF.severity_ext(Fb)
    for i in range(ndraw):
        w = wrng.dirichlet(HF.EXT_W0 * A["dirichlet_concentration"] * len(HF.EXT_W0))
        runs = [simulate(ctx, "mcda_ext", test0, ndays, SEED + r, weights=w) for r in range(max(4, reps // 4))]
        s = summarise(runs, ndays)
        tau = kendalltau(base_rank, HF.severity_ext(Fb, w)).statistic
        top10 = len(set(np.argsort(-base_rank)[:10]) & set(np.argsort(-HF.severity_ext(Fb, w))[:10])) / 10
        wr.append({"w": w.round(3).tolist(), "mean_fault_days": s["mean_fault_days"], "found_share": s["found_share"],
                   "kendall_tau_real_ranking": float(tau), "top10_overlap_real": top10})
    W = pd.DataFrame(wr)
    out["weight_sensitivity"] = {"draws": ndraw, "mean_fault_days_p05_p50_p95": W.mean_fault_days.quantile([.05, .5, .95]).round(2).tolist(),
                                 "found_share_p05_p50_p95": W.found_share.quantile([.05, .5, .95]).round(3).tolist(),
                                 "kendall_tau_p05_p50": W.kendall_tau_real_ranking.quantile([.05, .5]).round(3).tolist(),
                                 "top10_overlap_p05_p50": W.top10_overlap_real.quantile([.05, .5]).round(2).tolist(),
                                 "draws_detail": wr}
    print("weights done", round(time.time() - t0), flush=True)
    out["feedback_bias"] = feedback_bias(ctx, test0, ndays, reps=6 if FAST else 16)
    print("feedback done", round(time.time() - t0), flush=True)
    out["real_rank_stability"], example = real_stability(ctx, model, dix)
    example.to_csv(f"{C.RES}/a_example_ranked_list_2026-12-20.csv", index=False)
    out["runtime_s"] = round(time.time() - t0)
    C.save_json(out, "a_maintenance_results.json")
    pd.DataFrame(res).T.drop(columns=["by_type_found_share", "by_type_mean_fault_days"]).to_csv(f"{C.RES}/a_policy_table.csv")
    print("done", out["runtime_s"])


def boot_ci(x, seed, n=2000):
    rng = np.random.default_rng(seed)
    b = [rng.choice(x, len(x)).mean() for _ in range(n)]
    return {"mean": float(x.mean()), "ci95": [float(np.quantile(b, .025)), float(np.quantile(b, .975))]}


def discrimination(ctx, model, d0, ndays, reps=6):
    H = len(ctx.E.hours)
    ys, P = [], {"learned_p": [], "mcda_ext": [], "mcda_c8": [], "rule": []}
    for r in range(reps):
        rng = np.random.default_rng(SEED + 5000 + r)
        faults = make_faults(ctx, d0, ndays, rng, rate=0.5)
        modified = {f["j"]: ctx.E._column_aggregates(f["j"], faulted_column(ctx, f, H)) for f in faults}
        byj = {f["j"]: f for f in faults}
        for D in range(d0 + 2, d0 + ndays, 3):
            F = ctx.feat(D, modified)
            ys.append([1 if (j in byj and byj[j]["onset_h"] < D * 24) else 0 for j in range(ctx.n)])
            P["learned_p"].append(model.predict_proba(HF.design_matrix(F))[:, 1])
            P["mcda_ext"].append(HF.severity_ext(F))
            P["mcda_c8"].append(HF.severity_c8(F) * (0.5 + 0.5 * ctx.relevance))
            P["rule"].append(HF.rule_tier(F) * 10 + HF.severity_ext(F))
    y = np.concatenate(ys)
    return {k: round(float(roc_auc_score(y, np.concatenate(v))), 3) for k, v in P.items()} | {"n": int(len(y)), "pos": int(y.sum())}


def feedback_bias(ctx, d0, ndays, reps):
    """Selective labels: a model refitted weekly on its own field outcomes, with and without blind random controls."""
    out = {}
    H = len(ctx.E.hours)
    for variant in ("greedy_self_trained", "blind_mix_self_trained"):
        aucs, naive_prec, true_prev, found, fdays, coef_na = [], [], [], [], [], []
        for r in range(reps):
            cache = {"m": None, "last": -99}

            def field_model(D, log, cache=cache):
                if D - cache["last"] >= 7 and len(log["labels"]) >= 30:
                    X = np.vstack([l[1] for l in log["labels"]])
                    y = np.array([l[2] for l in log["labels"]])
                    if 0 < y.sum() < len(y):
                        cache["m"] = LogisticRegression(max_iter=2000).fit(X, y)
                        cache["last"] = D
                return cache["m"]
            pol = "learned_p" if variant.startswith("greedy") else "blind_mix"
            res, log = simulate(ctx, pol, d0, ndays, SEED + 300 + r, field_model=field_model)
            m = cache["m"]
            # evaluate the final self-trained model on ALL sensor-days of a fresh fault draw (truth known in simulation)
            rng = np.random.default_rng(SEED + 9000 + r)
            faults = make_faults(ctx, d0, ndays, rng, rate=0.5)
            modified = {f["j"]: ctx.E._column_aggregates(f["j"], faulted_column(ctx, f, H)) for f in faults}
            byj = {f["j"]: f for f in faults}
            ys, ps = [], []
            for D in range(d0 + 14, d0 + ndays, 4):
                F = ctx.feat(D, modified)
                ys.append([1 if (j in byj and byj[j]["onset_h"] < D * 24) else 0 for j in range(ctx.n)])
                ps.append(m.predict_proba(HF.design_matrix(F))[:, 1] if m is not None else HF.severity_ext(F))
            y = np.concatenate(ys)
            aucs.append(roc_auc_score(y, np.concatenate(ps)))
            labs = np.array([l[2] for l in log["labels"]])
            naive_prec.append(labs.mean())
            true_prev.append(y.mean())
            found.append(np.mean([x["found"] for x in res]))
            fdays.append(np.mean([x["fault_days"] for x in res]))
        out[variant] = {"auc_all_sensor_days_mean": float(np.mean(aucs)), "auc_min_max": [float(np.min(aucs)), float(np.max(aucs))],
                        "field_hit_rate": float(np.mean(naive_prec)), "true_prevalence": float(np.mean(true_prev)),
                        "found_share": float(np.mean(found)), "mean_fault_days": float(np.mean(fdays)), "reps": reps}
    return out


def real_stability(ctx, model, dix):
    """Weekly rankings on the unmodified data: consecutive-week Kendall tau and top-10 overlap."""
    mondays = pd.date_range("2026-10-05", "2026-12-14", freq="7D", tz="UTC")
    R = {}
    for m in mondays:
        F = ctx.feat(dix(m.strftime("%Y-%m-%d")), {})
        R[m] = {"mcda_ext": HF.severity_ext(F), "mcda_c8": HF.severity_c8(F) * (0.5 + 0.5 * ctx.relevance),
                "learned_p": model.predict_proba(HF.design_matrix(F))[:, 1]}
    out = {}
    for key in ("mcda_ext", "mcda_c8", "learned_p"):
        taus, ov = [], []
        for a, b in zip(mondays[:-1], mondays[1:]):
            taus.append(kendalltau(R[a][key], R[b][key]).statistic)
            ov.append(len(set(np.argsort(-R[a][key])[:10]) & set(np.argsort(-R[b][key])[:10])) / 10)
        out[key] = {"kendall_tau_median": float(np.median(taus)), "kendall_tau_range": [float(min(taus)), float(max(taus))],
                    "top10_overlap_median": float(np.median(ov)), "top10_overlap_range": [float(min(ov)), float(max(ov))]}
    # example ranked list as of 2026-12-20 (data before that day) - offline research output, not routed
    D = dix("2026-12-20")
    F = ctx.feat(D, {})
    sev = HF.severity_ext(F)
    p = model.predict_proba(HF.design_matrix(F))[:, 1]
    T = HF.ext_terms(F)
    rows = []
    for j in np.argsort(-sev)[:25]:
        f = F.loc[j]
        why = []
        if f.nodata:
            why.append(f"no usable data in last 3 d (last usable {int(f.days_since_ok)} d ago); remote feed check first")
        if f.missing >= 0.1 and not f.nodata:
            why.append(f"{f.missing:.0%} of expected hours missing (3 d)")
        if f.frozen_h > 0:
            why.append(f"{int(f.frozen_h)} frozen hours")
        if np.isfinite(f.offset) and abs(f.offset) >= 0.1:
            why.append(f"level vs peers shifted {np.expm1(f.offset):+.0%} against own 30-8 d baseline")
        if np.isfinite(f.instability) and f.instability >= 0.05:
            why.append(f"day-to-day jumps {f.instability:.2f} log")
        if np.isfinite(f.timing) and f.timing >= 0.02:
            why.append(f"peer correlation higher at a shifted hour (+{f.timing:.2f})")
        if np.isfinite(f.decoupling) and f.decoupling >= 0.1:
            why.append(f"decoupled from peers (corr down {f.decoupling:.2f})")
        if np.isfinite(f.noise) and f.noise >= 0.2:
            why.append(f"hour-to-hour noise up {np.expm1(f.noise):+.0%}")
        if ctx.meta.anchor.values[j]:
            why.append("calibration anchor (<= 2 km of CPCB)")
        rows.append({"rank": len(rows) + 1, "sensor_id": ctx.E.cols[j], "network": ctx.meta.network.values[j],
                     "priority_score": round(float(sev[j]), 3), "learned_fault_score": round(float(p[j]), 3),
                     "evidence": "low" if f.nodata or not np.isfinite(f.offset) else "ok",
                     "reasons": "; ".join(why) or "weak evidence"})
    return out, pd.DataFrame(rows)


if __name__ == "__main__":
    main()
