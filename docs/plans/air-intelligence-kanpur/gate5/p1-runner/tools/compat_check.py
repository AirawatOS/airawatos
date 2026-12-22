"""Cross-version check: run the runner over pre-generated IN folders with THIS interpreter (e.g. python3.12 +
pandas 2.2.x + numpy 2.x, the Docker pins) and compare its outputs with a reference OUT from another interpreter.
Usage: python tools/compat_check.py run  <inputs_root> <out>      (inputs_root holds in_<YYYYmmddHHMM>/ folders)
       python tools/compat_check.py diff <out_a> <out_b>"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def run(root, out):
    import numpy, pandas
    from p1runner.runner import Runner
    for d in sorted(x for x in os.listdir(root) if x.startswith("in_")):
        Runner(os.path.join(root, d), out).run()
    print(json.dumps({"python": sys.version.split()[0], "pandas": pandas.__version__, "numpy": numpy.__version__, "runs": len(os.listdir(root))}))


def load(out, sub):
    from p1runner import ledger as L
    ok, n, why = L.verify(os.path.join(out, sub))
    assert ok, why
    return L.read_all(os.path.join(out, sub))


def diff(a, b):
    worst, n = 0.0, 0
    for sub, key, fields in (("predictions", ("target_hour", "station", "model"), ("y_pred", "pred_lo", "pred_hi")),
                             ("estimates", ("target_hour", "station"), ("y_pred",)),
                             ("eligibility", ("day", "instance", "sensor_id"), ("reliability_weight",))):
        A = {tuple(r[k] for k in key): r for r in load(a, sub)}; B = {tuple(r[k] for k in key): r for r in load(b, sub)}
        assert A.keys() == B.keys(), (sub, len(A), len(B))
        for k in A:
            if sub == "eligibility":
                assert A[k]["class"] == B[k]["class"], (k, A[k]["class"], B[k]["class"])
            if sub == "estimates":
                assert A[k]["method"] == B[k]["method"], k
            for f in fields:
                x, y = A[k].get(f), B[k].get(f)
                assert (x is None) == (y is None), (sub, k, f, x, y)
                if x is not None:
                    worst = max(worst, abs(x - y) / max(1.0, abs(x))); n += 1
    print(json.dumps({"compared_values": n, "max_relative_difference": worst}))
    assert worst < 1e-6


if __name__ == "__main__":
    {"run": run, "diff": diff}[sys.argv[1]](*sys.argv[2:])
