"""Causal daily health features per sensor (window = 3 days before day D; baseline = days D-30..D-8).

Built from daily aggregates so a single sensor column can be recomputed in about a millisecond after a fault is
injected or repaired. The network consensus (median) is fixed from the unmodified data (documented approximation:
a few faulty sensors out of 50-60 barely move a median)."""
import numpy as np
import pandas as pd

import common as C

LAGS = (-2, -1, 0, 1, 2)
FEATS = ["missing", "frozen_h", "offset", "instability", "decoupling", "timing", "noise", "days_since_ok", "nodata"]


class Engine:
    def __init__(self, RAW, meta, consensus_okv):
        self.hours = RAW.index
        self.cols = list(RAW.columns)
        self.meta = meta.loc[self.cols]
        nm = C.network_median(consensus_okv, meta)
        self.M = np.column_stack([nm[n].values for n in self.meta.network])  # hours x sensors consensus (log)
        self.netrep = np.column_stack([(nm[n + "_n"] >= 0.5 * (meta.network == n).sum()).values for n in self.meta.network])
        self.day = (self.hours.normalize() - self.hours[0].normalize()).days.values
        self.ndays = self.day.max() + 1
        self.days = pd.date_range(self.hours[0].normalize(), periods=self.ndays, freq="D")
        H = len(self.hours)
        self.Mlag = {l: np.vstack([self.M[l:], np.full((l, self.M.shape[1]), np.nan)]) if l > 0 else
                     (np.vstack([np.full((-l, self.M.shape[1]), np.nan), self.M[:H + l]]) if l < 0 else self.M) for l in LAGS}
        self.agg = {}
        self.RAW0 = RAW.values.copy()
        for j in range(len(self.cols)):
            self.agg[j] = self._column_aggregates(j, self.RAW0[:, j])

    @staticmethod
    def qa(v):
        ok = np.isfinite(v) & (v >= 0.5) & (v <= 999.0)
        # frozen: identical value in a run of >= 6 consecutive hours
        fr = np.zeros(len(v), bool)
        same = np.zeros(len(v), bool)
        same[1:] = (v[1:] == v[:-1]) & np.isfinite(v[1:])
        run = 0
        start = 0
        for i in range(len(v)):
            if same[i]:
                run += 1
            else:
                if run + 1 >= 6:
                    fr[start:i] = True
                run = 0
                start = i
        if run + 1 >= 6:
            fr[start:] = True
        return ok & ~fr, fr

    def _column_aggregates(self, j, v):
        ok, fr = self.qa(v)
        lx = np.where(ok, np.log(np.where(ok, v, 1.0)), np.nan)
        m = self.M[:, j]
        r = lx - m
        nd = self.ndays
        dd = self.day
        rep = self.netrep[:, j]
        A = {}
        A["n_exp"] = np.bincount(dd, weights=rep.astype(float), minlength=nd)
        A["n_ok"] = np.bincount(dd, weights=(ok & rep).astype(float), minlength=nd)
        A["frozen"] = np.bincount(dd, weights=fr.astype(float), minlength=nd)
        A["any_ok"] = np.bincount(dd, weights=ok.astype(float), minlength=nd)
        # daily median residual (>= 6 ok hours)
        rmed = np.full(nd, np.nan)
        df = pd.DataFrame({"d": dd, "r": r}).dropna()
        if len(df):
            g = df.groupby("d").r
            med, cnt = g.median(), g.size()
            med = med[cnt >= 6]
            rmed[med.index.values] = med.values
        A["rmed"] = rmed
        for l in LAGS:
            b = self.Mlag[l][:, j]
            both = np.isfinite(lx) & np.isfinite(b)
            a_ = np.where(both, lx, 0.0)
            b_ = np.where(both, b, 0.0)
            A[f"c{l}"] = np.stack([np.bincount(dd, weights=w, minlength=nd) for w in
                                   (both.astype(float), a_, b_, a_ * b_, a_ * a_, b_ * b_)])
        dr = np.full(len(r), np.nan)
        dr[1:] = r[1:] - r[:-1]
        okd = np.isfinite(dr)
        A["d2"] = np.bincount(dd, weights=np.where(okd, dr * dr, 0.0), minlength=nd)
        A["dn"] = np.bincount(dd, weights=okd.astype(float), minlength=nd)
        # last ok day index
        A["ok_day"] = A["any_ok"] > 0
        return A

    def set_column(self, j, v):
        self.agg[j] = self._column_aggregates(j, v)

    def reset_column(self, j):
        self.agg[j] = self._column_aggregates(j, self.RAW0[:, j])

    @staticmethod
    def _corr(S):
        n, sa, sb, sab, saa, sbb = S
        if n < 24:
            return np.nan
        cov = sab / n - sa * sb / n / n
        va = saa / n - (sa / n) ** 2
        vb = sbb / n - (sb / n) ** 2
        if va <= 1e-9 or vb <= 1e-9:
            return np.nan
        return cov / np.sqrt(va * vb)

    def features(self, D, cols=None):
        """Feature table for day index D (uses days < D only)."""
        cols = range(len(self.cols)) if cols is None else cols
        w0, w1 = max(D - 3, 0), D
        b0, b1 = max(D - 30, 0), max(D - 7, 0)
        rows = []
        for j in cols:
            A = self.agg[j]
            ne = A["n_exp"][w0:w1].sum()
            nok = A["n_ok"][w0:w1].sum()
            f = {}
            f["missing"] = 1 - nok / ne if ne > 0 else 1.0
            f["frozen_h"] = A["frozen"][w0:w1].sum()
            rw = A["rmed"][w0:w1]
            rb = A["rmed"][b0:b1]
            f["offset"] = (np.nanmedian(rw) - np.nanmedian(rb)) if (np.isfinite(rw).sum() >= 1 and np.isfinite(rb).sum() >= 5) else np.nan
            rj = A["rmed"][max(w0 - 1, 0):w1]
            dj = np.abs(np.diff(rj))
            f["instability"] = np.nanmean(dj) if np.isfinite(dj).sum() >= 1 else np.nan
            cw = {l: self._corr(A[f"c{l}"][:, w0:w1].sum(axis=1)) for l in LAGS}
            cb0 = self._corr(A["c0"][:, b0:b1].sum(axis=1)) if b1 > b0 else np.nan
            f["decoupling"] = cb0 - cw[0] if np.isfinite(cb0) and np.isfinite(cw[0]) else np.nan
            nz = [cw[l] for l in LAGS if l != 0 and np.isfinite(cw[l])]
            f["timing"] = (max(nz) - cw[0]) if nz and np.isfinite(cw[0]) else np.nan
            dnw, dnb = A["dn"][w0:w1].sum(), A["dn"][b0:b1].sum()
            f["noise"] = (0.5 * np.log((A["d2"][w0:w1].sum() / dnw) / (A["d2"][b0:b1].sum() / dnb))
                          if dnw >= 24 and dnb >= 72 and A["d2"][b0:b1].sum() > 0 and A["d2"][w0:w1].sum() > 0 else np.nan)
            okd = np.nonzero(A["ok_day"][:D])[0]
            f["days_since_ok"] = (D - 1 - okd[-1]) if len(okd) else 99.0
            f["nodata"] = float(nok == 0)
            f["col"] = j
            rows.append(f)
        return pd.DataFrame(rows).set_index("col")


def severity_c8(F):
    """C8 severity (weights 0.30/0.25/0.25/0.20) with the no-data floor 0.6 and drift=0.5 when not computable."""
    w = C.CFG["a_maintenance"]["mcda_weights_C8"]
    off = F.offset.abs().fillna(-1)
    s = (w["missing"] * C.pl(F.missing, 0.1, 0.6) + w["frozen"] * C.pl(F.frozen_h, 0, 24)
         + w["offset"] * np.where(off < 0, 0.5, C.pl(off, 0.1, 0.5)) + w["instability"] * C.pl(F.instability.fillna(0), 0.05, 0.3))
    return np.where(F.nodata > 0, np.maximum(s, 0.6), s)


EXT_TERMS = ["missing", "frozen", "offset", "instability", "timing", "decoupling", "noise"]
EXT_W0 = np.array([0.20, 0.15, 0.15, 0.15, 0.15, 0.10, 0.10])


def ext_terms(F):
    return np.column_stack([
        C.pl(F.missing, 0.1, 0.6),
        C.pl(F.frozen_h, 0, 24),
        C.pl(F.offset.abs().fillna(0), 0.1, 0.5),
        C.pl(F.instability.fillna(0), 0.05, 0.3),
        C.pl(F.timing.fillna(0), 0.02, 0.15),
        C.pl(F.decoupling.fillna(0), 0.1, 0.4),
        C.pl(F.noise.fillna(0), 0.2, 0.7),
    ])


def severity_ext(F, w=EXT_W0):
    s = ext_terms(F) @ w
    return np.where(F.nodata > 0, np.maximum(s, 0.6), s)


def rule_tier(F):
    t = np.zeros(len(F))
    t = np.where((F.timing.fillna(0) >= 0.1) | (F.decoupling.fillna(0) >= 0.25) | (F.noise.fillna(0) >= 0.4), 1, t)
    t = np.where((F.offset.abs().fillna(0) >= 0.3) | (F.missing >= 0.5), 2, t)
    t = np.where((F.nodata > 0) | (F.frozen_h >= 12), 3, t)
    return t


def design_matrix(F):
    X = F[["missing", "frozen_h", "offset", "instability", "decoupling", "timing", "noise", "nodata"]].copy()
    X["abs_offset"] = X.offset.abs()
    X["frozen_h"] = np.log1p(X.frozen_h)
    for c in ["offset", "abs_offset", "instability", "decoupling", "timing", "noise"]:
        X[c + "_na"] = X[c].isna().astype(float)
        X[c] = X[c].fillna(0.0)
    return X.drop(columns=["offset"]).values
