"""Generic experiment scoring for Model Lab (ADR-0134 extension; Model Lab S2). Domain-free and dependency-free (pure
Python, standard runtime). Domain engines produce PREDICTIONS; this module only scores them.

Predictions: one row per (row_id, model) — {row_id, model, y_pred, [pred_lo, pred_hi], [fold]} plus any declared group
columns (station, network, regime, …). Truth: one row per row_id — {row_id, y_true, [groups…]}. A row the model did not
predict is simply absent (or y_pred null) — that is COVERAGE, reported separately, never folded into the error.

score(config, truth_rows, prediction_rows) →
  {evaluation_population: {rows, hash}, models: {m: {coverage, own: metrics, common: metrics, by_group: {...}}},
   common_population: {rows, hash}, ablation: {...}, truth_set, objective, task_type}
Metrics (regression): n, mae, rmse, bias, r2, median_abs_pct, interval coverage (when lo/hi given) and mean width."""
import hashlib, json, math

TASKS = {"regression", "classification", "forecasting", "spatial_interpolation", "anomaly_detection", "ranking", "simulation"}
OBJECTIVES = {"regional_pollution", "sensor_calibration", "spatial_pollution", "expected_sensor_response",
              "sensor_fault_detection", "pollution_diagnosis", "generic"}


def population_hash(row_ids):
    h = hashlib.sha256()
    for r in sorted(str(x) for x in row_ids):
        h.update(r.encode()); h.update(b"\n")
    return "sha256:" + h.hexdigest()


def _num(v):
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def regression_metrics(pairs):
    """pairs: [(y_true, y_pred, lo|None, hi|None)] → metrics dict (None-safe)."""
    pairs = [(y, p, lo, hi) for y, p, lo, hi in pairs if y is not None and p is not None]
    n = len(pairs)
    if not n:
        return {"n": 0}
    err = [p - y for y, p, _, _ in pairs]
    ys = [y for y, _, _, _ in pairs]; ybar = sum(ys) / n
    sst = sum((y - ybar) ** 2 for y in ys); sse = sum(e * e for e in err)
    rel = sorted(abs(e) / max(abs(y), 1.0) for e, y in zip(err, ys))
    out = {"n": n, "mae": round(sum(abs(e) for e in err) / n, 3), "rmse": round(math.sqrt(sse / n), 3),
           "bias": round(sum(err) / n, 3), "r2": round(1 - sse / sst, 4) if sst > 0 else None,
           "median_abs_pct": round(100 * rel[n // 2] if n % 2 else 100 * (rel[n // 2 - 1] + rel[n // 2]) / 2, 2)}
    iv = [(y, lo, hi) for y, _, lo, hi in pairs if lo is not None and hi is not None]
    if iv:
        out["interval_coverage"] = round(sum(1 for y, lo, hi in iv if lo <= y <= hi) / len(iv), 4)
        out["interval_mean_width"] = round(sum(hi - lo for _, lo, hi in iv) / len(iv), 3)
        out["interval_n"] = len(iv)
    return out


def score(config, truth_rows, prediction_rows):
    task = config.get("task_type", "regression")
    if task not in TASKS:
        raise ValueError(f"unknown task_type {task!r}")
    if task not in ("regression", "forecasting", "spatial_interpolation"):
        raise NotImplementedError(f"{task}: scorer planned for Model Lab S5")
    obj = config.get("objective", "generic")
    if obj not in OBJECTIVES:
        raise ValueError(f"unknown objective {obj!r}")
    groups = list(config.get("group_by") or [])
    truth = {}
    for t in truth_rows:
        y = _num(t.get("y_true"))
        if y is not None:
            truth[str(t["row_id"])] = dict(t, y_true=y)
    preds = {}
    for p in prediction_rows:
        rid = str(p["row_id"])
        if rid not in truth:
            continue                                            # outside the evaluation population — ignored, counted
        yp = _num(p.get("y_pred"))
        if yp is None:
            continue
        preds.setdefault(p["model"], {})[rid] = (yp, _num(p.get("pred_lo")), _num(p.get("pred_hi")))
    models = list(config.get("models") or sorted(preds))
    pop = list(truth)
    common = [r for r in pop if all(r in preds.get(m, {}) for m in models)]
    out = {"task_type": task, "objective": obj, "truth_set": config.get("truth_set"), "estimand": config.get("estimand"),
           "availability": config.get("availability"), "evaluation_population": {"rows": len(pop), "hash": population_hash(pop)},
           "common_population": {"rows": len(common), "hash": population_hash(common)}, "models": {}}
    for m in models:
        mp = preds.get(m, {})
        own = [(truth[r]["y_true"],) + mp[r] for r in mp]
        com = [(truth[r]["y_true"],) + mp[r] for r in common]
        res = {"coverage": round(len(mp) / len(pop), 4) if pop else None, "own": regression_metrics(own), "common": regression_metrics(com)}
        if groups:
            res["by_group"] = {}
            for g in groups:
                buckets = {}
                for r in common:
                    buckets.setdefault(str(truth[r].get(g)), []).append((truth[r]["y_true"],) + mp[r])
                res["by_group"][g] = {k: regression_metrics(v) for k, v in sorted(buckets.items())}
        out["models"][m] = res
    base = config.get("ablation_baseline")
    if base and base in out["models"]:
        b = out["models"][base]["common"]
        out["ablation"] = {m: {"delta_mae": round(v["common"]["mae"] - b["mae"], 3), "delta_rmse": round(v["common"]["rmse"] - b["rmse"], 3)}
                           for m, v in out["models"].items() if m != base and v["common"].get("n")}
    return out


def validate_config(cfg):
    """The experiment record a domain engine must fill (Model Lab S1 fields). → list of problems (empty = valid)."""
    need = ["task_type", "objective", "truth_set", "estimand", "dataset_refs", "split", "exclusion_policy", "models",
            "code_version", "seed", "availability"]
    probs = [f"missing {k}" for k in need if cfg.get(k) in (None, "", [])]
    for d in cfg.get("dataset_refs") or []:
        if not str(d.get("sha256", "")).startswith(("sha256:", "sha2-256:")):
            probs.append(f"dataset {d.get('id')} has no content hash")
    if cfg.get("availability") not in (None, "retrospective", "operational_nowcast", "forecast"):
        probs.append("availability must be retrospective | operational_nowcast | forecast")
    if cfg.get("objective") == "sensor_calibration" and cfg.get("estimand") == "network_consensus":
        probs.append("a calibration model must estimate an ambient or reference quantity, not network consensus")
    return probs


if __name__ == "__main__":
    import sys
    c = json.load(open(sys.argv[1])); t = [json.loads(l) for l in open(sys.argv[2])]; p = [json.loads(l) for l in open(sys.argv[3])]
    print(json.dumps(score(c, t, p), indent=1))
