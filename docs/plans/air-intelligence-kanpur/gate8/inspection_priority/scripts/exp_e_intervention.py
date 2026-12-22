"""(e) Verification of interventions: DESIGN ONLY (no intervention exists). Power and false-positive rates of three
before/after designs, computed on the real Kanpur daily series with pseudo-interventions (a multiplicative local
reduction added after a random date at a random site). Nothing here says that any intervention happened."""
import sys
import time
import warnings

import numpy as np
import pandas as pd

import common as C

warnings.filterwarnings("ignore", category=RuntimeWarning)
E = C.CFG["e_intervention"]
SEED = C.CFG["seed"]
FAST = "--fast" in sys.argv


def main():
    t0 = time.time()
    rng = np.random.default_rng(SEED + 5)
    d = C.load()
    meta = d["meta"]
    R, nm = C.residuals(d["OKV"], d["meta"])
    L = np.log(d["OKV"].where(d["OKV"] > 0))
    day = R.index.floor("D")
    cnt = R.notna().groupby(day).sum()
    Rd = R.groupby(day).median().where(cnt >= 12)          # daily median residual vs own network
    Ld = L.groupby(day).median().where(cnt >= 12)          # daily median log concentration (raw level)
    days = Rd.index
    in_aoi = [s for s in meta.index if meta.at[s, "in_aoi"]]
    out = {"seed": SEED + 5, "designs": {
        "pre_post_raw": "site only: mean log concentration after minus before (no control)",
        "pre_post_residual": "site only: residual vs the city network median, after minus before",
        "did_controls": "difference-in-differences of the residual: site minus mean of its 5 nearest eligible sensors (> 1 km, not same site)"}}
    res = []
    n = 120 if FAST else E["n_placebo"]
    for pre_w in (1, E["pre_weeks"]):
        for post_w in E["post_weeks"]:
            stats = {k: [] for k in ("pre_post_raw", "pre_post_residual", "did_controls")}
            tries = 0
            while len(stats["did_controls"]) < n and tries < n * 20:
                tries += 1
                s = in_aoi[rng.integers(len(in_aoi))]
                lo = days[0] + pd.Timedelta(days=7 * pre_w)
                hi = days[-1] - pd.Timedelta(days=7 * post_w)
                if hi <= lo:
                    break
                T = lo + pd.Timedelta(days=int(rng.integers((hi - lo).days)))
                pre = (days >= T - pd.Timedelta(days=7 * pre_w)) & (days < T)
                post = (days >= T) & (days < T + pd.Timedelta(days=7 * post_w))
                if Rd.loc[pre, s].notna().sum() < 0.7 * pre.sum() or Rd.loc[post, s].notna().sum() < 0.7 * post.sum():
                    continue
                dd = np.hypot(meta.x - meta.at[s, "x"], meta.y - meta.at[s, "y"])
                cand = [c for c in dd.sort_values().index if c != s and dd[c] > 1.0
                        and Rd.loc[pre, c].notna().sum() >= 0.7 * pre.sum() and Rd.loc[post, c].notna().sum() >= 0.7 * post.sum()]
                ctrl = cand[: E["n_controls"]]
                if len(ctrl) < 3:
                    continue
                stats["pre_post_raw"].append(Ld.loc[post, s].mean() - Ld.loc[pre, s].mean())
                stats["pre_post_residual"].append(Rd.loc[post, s].mean() - Rd.loc[pre, s].mean())
                cd = Rd.loc[post, ctrl].mean() - Rd.loc[pre, ctrl].mean()
                stats["did_controls"].append((Rd.loc[post, s].mean() - Rd.loc[pre, s].mean()) - cd.mean())
            for k, v in stats.items():
                v = np.array(v)
                thr = np.quantile(np.abs(v), 1 - E["alpha"])  # placebo-calibrated two-sided threshold
                row = {"pre_weeks": pre_w, "post_weeks": post_w, "design": k, "n_placebo": len(v),
                       "placebo_sd_log": float(v.std()), "threshold_log": float(thr),
                       "naive_fpr_at_10pct": float(np.mean(np.abs(v) > -np.log(0.9)))}
                for eff in E["effects"]:
                    shift = np.log(1 - eff)
                    row[f"power_{int(eff * 100)}pct"] = float(np.mean(np.abs(v + shift) > thr))
                # minimum detectable reduction at 80% power
                grid = np.linspace(0.01, 0.8, 80)
                mde = next((g for g in grid if np.mean(np.abs(v + np.log(1 - g)) > thr) >= 0.8), np.nan)
                row["mde80_pct"] = float(100 * mde) if np.isfinite(mde) else None
                res.append(row)
            print(pre_w, post_w, round(time.time() - t0), flush=True)
    df = pd.DataFrame(res)
    df.to_csv(f"{C.RES}/e_power_table.csv", index=False)
    out["table"] = res
    out["runtime_s"] = round(time.time() - t0)
    C.save_json(out, "e_intervention_results.json")
    print(df[["pre_weeks", "post_weeks", "design", "placebo_sd_log", "naive_fpr_at_10pct", "power_20pct", "mde80_pct"]].to_string())


if __name__ == "__main__":
    main()
