"""C6 sensor-health detectors (Air Intelligence, Kanpur) -- small, explainable, versioned functions.

Conventions
-----------
* Hourly data are wide pandas DataFrames: index = UTC hour (regular, no holes), columns = sensor_id.
* Every detector is CAUSAL: the alarm at hour t uses only data at hours <= t (contemporaneous peer values at t are
  an explicit leave-out, never the sensor itself).  Daily detectors place their alarm at the last hour of the UTC day.
* Every detector returns (alarm: bool DataFrame, score: float DataFrame).  The score is a deviation statistic in the
  detector's own units (log-ratio, hours, correlation...).  It is NOT a probability of fault and is not calibrated
  as one.
* Health evidence (these detectors) is kept separate from corrected concentration (calibration functions at the
  bottom return concentrations and parameter trajectories as different objects).

Resolutions: hour (gap, frozen, spike), 6-72 h (delay, clipping, replay, bias), 3-14+ days (drift, RH response,
gain change-point, common-mode, calibration-parameter monitoring).
"""
import numpy as np
import pandas as pd

VERSION = "c6-detectors-1.0.0"
OFFSET = 10.0   # ug/m3 added before logs: damps low-concentration noise (sensor resolution ~1-5 ug/m3)

DEFAULTS = {
    "gap": {"max_gap_h": 3, "active_days": 7},
    "completeness": {"win_h": 24, "min_frac": 0.75, "base_win_h": 336, "base_min": 0.9},
    "delay": {"win_h": 48, "max_lag_h": 6, "min_corr": 0.5, "min_gain": 0.25, "persist_h": 6},
    "frozen": {"min_run_h": 4},
    "clip": {"win_h": 72, "min_at_cap": 3, "min_runs": 2, "tol": 0.005, "min_cons_range": 0.3},
    "replay": {"min_corr": 0.97, "exact_rms": 0.01, "min_diff_sd": 0.02},
    "spike": {"k": 0.0, "floor": 0.5, "med_win_h": 24, "mad_win_h": 168},
    "bias": {"short_h": 24, "base_h": 336, "thr": 0.25},
    "drift": {"recent_d": 7, "base_d": 21, "base_gap_d": 14, "slope_d": 14, "thr": 0.18, "level_guard": 0.69},
    "rh": {"win_h": 168, "rh0": 60.0, "rh_span": 40.0, "base_h": 504, "thr": 0.3, "min_obs": 72, "min_hvar": 0.01},
    "gain_cp": {"win_h": 168, "lag_h": 168, "thr": 0.25, "min_obs": 96},
    "common_mode": {"base_d": 14, "thr": 0.25, "breadth": 0.6, "ind_thr": 0.15, "persist_d": 5},
}


def p(name, **over):
    d = dict(DEFAULTS[name]); d.update(over); return d


def log1(x):
    return np.log(np.clip(x, 0, None) + OFFSET)


# ----------------------------------------------------------------------------------------------------- shared inputs
def consensus_leave_out(X, ok, net, min_peers=5):
    """Leave-self-out median of QA-ok same-network LOW-COST peers at the same hour (never CPCB)."""
    Xo = X.where(ok)
    C = pd.DataFrame(np.nan, index=X.index, columns=X.columns)
    for n, cols in net.groupby(net).groups.items():
        cols = [c for c in cols if c in X.columns]
        A = Xo[cols].to_numpy()
        fin = np.isfinite(A)
        for j, c in enumerate(cols):
            B = np.delete(A, j, axis=1)
            cnt = np.delete(fin, j, axis=1).sum(1)
            with np.errstate(all="ignore"):
                m = np.nanmedian(B, axis=1) if B.shape[1] else np.full(len(A), np.nan)
            m[cnt < min_peers] = np.nan
            C[c] = m
    return C


def residual(X, C):
    """Log-ratio of sensor to its consensus. A constant gain difference becomes a constant offset."""
    return log1(X) - log1(C)


def daily(df, how="median", min_obs=12):
    """Hourly wide frame -> daily (UTC) frame; days with < min_obs observations are NaN."""
    g = df.groupby(df.index.floor("D"))
    out = getattr(g, how)()
    out[g.count() < min_obs] = np.nan
    return out


def day_end_alarm(daily_alarm, hourly_index):
    """Place a daily alarm at hour 23 of that UTC day (the first moment the full day is available)."""
    A = pd.DataFrame(False, index=hourly_index, columns=daily_alarm.columns)
    ends = daily_alarm.index + pd.Timedelta(hours=23)
    keep = ends.isin(hourly_index)
    A.loc[ends[keep]] = daily_alarm.to_numpy()[keep].astype(bool)
    return A


# ------------------------------------------------------------------------------------------------ missing / delayed
def detect_gap(X, max_gap_h=3, active_days=7):
    """v1: alarm when an active sensor has produced no observation for >= max_gap_h hours.
    Active = it reported within the last active_days. Score = hours since last observation."""
    t = pd.Series(np.arange(len(X)), index=X.index)
    last = X.notna().mul(t, axis=0).where(X.notna()).ffill()
    since = (-last).add(t, axis=0)
    return (since >= max_gap_h) & (since <= 24 * active_days), since


def detect_completeness(X, win_h=24, min_frac=0.75, base_win_h=336, base_min=0.9):
    """v1: alarm when the last-24 h completeness drops below min_frac for a sensor that is normally >= base_min."""
    have = X.notna().astype(float)
    c = have.rolling(win_h, min_periods=win_h).mean()
    b = have.rolling(base_win_h, min_periods=base_win_h // 2).mean().shift(win_h)
    return (c < min_frac) & (b >= base_min), c


def detect_delay(X, C, win_h=48, max_lag_h=6, min_corr=0.5, min_gain=0.25, persist_h=6):
    """v1: timestamp offset / delayed observations. Rolling correlation of hourly log-changes of the sensor with its
    consensus at lag 0 versus lags +-1..max_lag_h (both directions computed causally). Alarm when the best non-zero
    lag beats lag 0 by min_gain and has corr >= min_corr for persist_h consecutive hours. Score = best lag (h)."""
    a = log1(X).diff(); c = log1(C).diff()
    mp = int(win_h * 0.75)
    c0 = a.rolling(win_h, min_periods=mp).corr(c)
    best = pd.DataFrame(-np.inf, index=X.index, columns=X.columns); lag = pd.DataFrame(0.0, index=X.index, columns=X.columns)
    for L in range(1, max_lag_h + 1):
        for sgn, r in ((+L, a.rolling(win_h, min_periods=mp).corr(c.shift(L))),       # sensor lags consensus
                       (-L, a.shift(L).rolling(win_h, min_periods=mp).corr(c))):     # sensor leads consensus
            r = r.fillna(-np.inf)
            upd = r > best
            best = best.where(~upd, r); lag = lag.where(~upd, float(sgn))
    cond = (best >= min_corr) & ((best - c0.fillna(0)) >= min_gain)
    alarm = cond.astype(int).rolling(persist_h, min_periods=persist_h).sum() >= persist_h
    return alarm, lag.where(cond, 0.0)


# ------------------------------------------------------------------------------------------- frozen / clipping
def run_length_equal(X):
    """Number of consecutive hours (including t) with value identical to the previous observed hour."""
    A = X.to_numpy(); run = np.zeros_like(A, dtype=float)
    for i in range(1, len(A)):
        eq = (A[i] == A[i - 1]) & np.isfinite(A[i])
        run[i] = np.where(eq, run[i - 1] + 1, 0)
    return pd.DataFrame(run + np.isfinite(A), index=X.index, columns=X.columns)


def detect_frozen(X, min_run_h=4):
    """v1: alarm when the same value repeats for >= min_run_h consecutive hours. Score = run length (h)."""
    run = run_length_equal(X)
    return run >= min_run_h, run


def detect_clipping(X, C, win_h=72, min_at_cap=3, min_runs=2, tol=0.005, min_cons_range=0.3):
    """v1: a ceiling. In the last win_h hours >= min_at_cap readings sit at the window maximum (within tol), in
    >= min_runs separate stretches, while the consensus at those hours spans >= min_cons_range in log units (the
    neighbours keep moving while the sensor stays at its ceiling). Separates clipping from a single frozen run.
    Score = hours at the ceiling within the window."""
    wmax = X.rolling(win_h, min_periods=24).max()
    thr = wmax * (1 - tol)
    A = X.to_numpy(); T = thr.to_numpy(); L = log1(C).to_numpy()
    n_at = np.zeros_like(A); n_runs = np.zeros_like(A)
    cmin = np.full_like(A, np.inf); cmax = np.full_like(A, -np.inf)
    for k in range(win_h):
        Ak = np.full_like(A, np.nan); Ak[k:] = A[:len(A) - k]
        Ak1 = np.full_like(A, np.nan); Ak1[k + 1:] = A[:len(A) - k - 1]
        Lk = np.full_like(A, np.nan); Lk[k:] = L[:len(A) - k]
        with np.errstate(invalid="ignore"):
            at = Ak >= T
            start = at & ~(Ak1 >= T)
        n_at += at; n_runs += start
        lk = np.where(at & np.isfinite(Lk), Lk, np.nan)
        cmin = np.fmin(cmin, np.where(np.isfinite(lk), lk, np.inf)); cmax = np.fmax(cmax, np.where(np.isfinite(lk), lk, -np.inf))
    crange = np.where(np.isfinite(cmax - cmin), cmax - cmin, 0.0)
    alarm = (n_at >= min_at_cap) & (n_runs >= min_runs) & (crange >= min_cons_range) & np.isfinite(A)
    return pd.DataFrame(alarm, index=X.index, columns=X.columns), pd.DataFrame(n_at, index=X.index, columns=X.columns)


# --------------------------------------------------------------------------------------------------------- replay
def detect_replay(X, min_corr=0.97, exact_rms=0.01, min_diff_sd=0.02, day_starts=None):
    """v1: replayed data. For each complete UTC day of a sensor (24 hourly values), compare the shape (z-normalised
    hourly log-changes) with EVERY 24-h stretch, at any hourly offset, of the sensor's own earlier series and of every
    other sensor's earlier series (stretch ending before the query starts). A near-perfect match (corr >= min_corr) is a
    replay. A contemporaneous/overlapping copy of ANOTHER sensor counts only if it is exact (level RMS <= exact_rms).
    Alarm at hour 23 of the day. Score = best match correlation; the source (sensor, offset) is returned in info."""
    cols = list(X.columns); A = log1(X).to_numpy().astype(np.float64)
    T, S = A.shape; W = 24
    from numpy.lib.stride_tricks import sliding_window_view
    win = sliding_window_view(A, W, axis=0)                     # (T-W+1, S, W)
    d = np.diff(win, axis=2)                                     # (T-W+1, S, W-1)
    sd = d.std(axis=2); valid = np.isfinite(d).all(axis=2) & (sd > min_diff_sd)
    z = (d - d.mean(axis=2, keepdims=True)) / np.where(sd > 0, sd, 1)[..., None]
    z[~valid] = 0.0
    z = z.astype(np.float32)
    nW = T - W + 1
    Zc = np.ascontiguousarray(z.transpose(1, 0, 2)).reshape(S * nW, W - 1)   # candidate rows: sensor-major
    score = np.full((T, S), np.nan); alarm = np.zeros((T, S), bool); info = []
    starts = range(0, T - W + 1, 24) if day_starts is None else day_starts
    for a in starts:
        q_ok = valid[a]
        if not q_ok.any():
            continue
        Q = z[a][q_ok]                                           # (nq, W-1)
        R = (Q @ Zc.T) / (W - 1)                                 # (nq, S*nW)
        R = R.reshape(len(Q), S, nW)
        past = np.zeros((S, nW), bool); past[:, :max(0, a - W + 1)] = True   # candidate ends before query start
        R_past = np.where(past[None], R, -1.0)
        qs = np.where(q_ok)[0]
        # exact contemporaneous copies of another sensor (window overlapping the query)
        lo, hi = max(0, a - W + 1), min(nW, a + W)
        for ii, s in enumerate(qs):
            Rs = R_past[ii].copy(); Rs[s, max(0, a - W + 1):] = -1.0        # own overlapping windows never count
            seg = R[ii][:, lo:hi].copy(); seg[s] = -1.0
            j = np.unravel_index(np.argmax(seg), seg.shape)
            if seg[j] >= 0.999:
                rms = np.sqrt(np.nanmean((win[lo + j[1], j[0]] - win[a, s]) ** 2))
                if rms <= exact_rms:
                    Rs[j[0], lo + j[1]] = 1.0
            k = np.unravel_index(np.argmax(Rs), Rs.shape)
            best = float(Rs[k]); score[a + W - 1, s] = best
            if best >= min_corr:
                alarm[a + W - 1, s] = True
                info.append({"sensor": cols[s], "day": str(X.index[a].date()), "corr": round(best, 4),
                             "source": cols[k[0]], "source_start": str(X.index[k[1]])})
    return (pd.DataFrame(alarm, index=X.index, columns=cols), pd.DataFrame(score, index=X.index, columns=cols), info)


# ------------------------------------------------------------------------------------------------- spikes / level
def detect_spike(R, k=6.0, floor=0.5, med_win_h=24, mad_win_h=168):
    """v1: Hampel-type. Deviation of the hour's residual from the median of the previous 24 h, in robust-scale
    units; alarm when > max(k*scale, floor) (floor in log units, 0.5 ~ x1.65). Score = signed deviation (log)."""
    med = R.rolling(med_win_h, min_periods=med_win_h // 2).median().shift(1)
    dev = R - med
    mad = dev.abs().rolling(mad_win_h, min_periods=48).median().shift(1) * 1.4826
    lim = np.maximum(k * mad.clip(lower=0.02), floor)
    return dev.abs() > lim, dev


def detect_bias(R, short_h=24, base_h=336, thr=0.25):
    """v1: systematic under/over-reporting relative to network consensus. Median residual of the last short_h hours
    versus the sensor's own median residual over the preceding base_h hours. Score = level change (log ratio)."""
    s = R.rolling(short_h, min_periods=short_h // 2).median()
    b = R.rolling(base_h, min_periods=base_h // 4).median().shift(short_h)
    dev = s - b
    return dev.abs() > thr, dev


def detect_drift(R, recent_d=7, base_d=21, base_gap_d=14, slope_d=14, thr=0.18, hourly_index=None, C=None,
                 level_guard=None):
    """v1: gradual drift (3-14 day resolution). Daily median residual; recent 7-day median versus a baseline that ends
    base_gap_d days earlier; alarm when |change| > thr AND the 14-day OLS slope has the same sign and accounts for
    >= half the change. Score = change (log ratio).
    Optional concentration guard: if consensus C is given and its level changed by more than level_guard (log) between
    the same baseline and recent windows, the alarm is withheld (a residual change during a large concentration change
    can be the sensor's normal non-linear response, not drift) -- reported as 'not assessable', not as healthy."""
    Rd = daily(R)
    rec = Rd.rolling(recent_d, min_periods=4).median()
    base = Rd.rolling(base_d, min_periods=10).median().shift(base_gap_d)
    dev = rec - base
    x = pd.Series(np.arange(len(Rd), dtype=float), index=Rd.index)
    xr = pd.DataFrame({c: x for c in Rd.columns})
    xr = xr.where(Rd.notna())
    cov = Rd.rolling(slope_d, min_periods=8).cov(xr); var = xr.rolling(slope_d, min_periods=8).var()
    slope = cov / var
    al = (dev.abs() > thr) & (np.sign(slope) == np.sign(dev)) & ((slope * slope_d).abs() > thr / 2)
    if C is not None and level_guard is not None:
        Ld = daily(log1(C))
        lch = Ld.rolling(recent_d, min_periods=4).median() - Ld.rolling(base_d, min_periods=10).median().shift(base_gap_d)
        al = al & ~(lch.abs() > level_guard)
    idx = R.index if hourly_index is None else hourly_index
    return day_end_alarm(al.fillna(False), idx), dev


def rolling_ols_slope(y, x, win, min_obs):
    m = y.notna() & x.notna()
    y = y.where(m); x = x.where(m)
    cov = y.rolling(win, min_periods=min_obs).cov(x); var = x.rolling(win, min_periods=min_obs).var()
    return cov / var, var


def detect_rh_response(R, RH, win_h=168, rh0=60.0, rh_span=40.0, base_h=504, thr=0.3, min_obs=72, min_hvar=0.01):
    """v1: abnormal humidity response. Rolling 7-day OLS slope of the residual on humidity excess
    h = clip((RH-rh0)/rh_span, 0, 1) (sensor-measured RH). The consensus already carries the shared humidity effect,
    so the slope measures THIS sensor's extra response. Alarm when the slope exceeds its own trailing 3-week median
    (ending one window earlier) by > thr. Score = slope change (log ratio per unit h)."""
    h = ((RH - rh0) / rh_span).clip(0, 1)
    b, var = rolling_ols_slope(R, h, win_h, min_obs)
    b = b.where(var >= min_hvar)
    base = b.rolling(base_h, min_periods=base_h // 4).median().shift(win_h)
    dev = b - base
    return dev.abs() > thr, dev


def detect_gain_changepoint(X, C, win_h=168, lag_h=168, thr=0.25, min_obs=96):
    """v1: change in the sensor's RESPONSE GAIN. Rolling 7-day OLS slope of log(sensor) on log(consensus) (a gain of
    1 = moves proportionally with the neighbourhood); change versus one window earlier, minus the regional term (the
    median change of all sensors at that hour) so a network-wide change is not blamed on one sensor.
    Score = gain change net of the regional term."""
    g, var = rolling_ols_slope(log1(X), log1(C), win_h, min_obs)
    g = g.where(var > 0.02)
    ch = g - g.shift(lag_h)
    regional = ch.median(axis=1)
    dev = ch.sub(regional, axis=0)
    return dev.abs() > thr, dev


def parameter_trajectory_monitor(G, ref_lo_d=28, ref_hi_d=14, thr=0.15, regional=True):
    """v1: monitors a DAILY calibration-parameter trajectory G (days x sensors; e.g. log gain from a rolling or Kalman
    calibration). Change = G(d) - median G over days [d-ref_lo_d, d-ref_hi_d), minus the regional term (median change
    of the OTHER sensors) when regional=True. Score = net change (log units)."""
    base = G.rolling(ref_lo_d - ref_hi_d, min_periods=5).median().shift(ref_hi_d)
    ch = G - base
    if regional and G.shape[1] > 1:
        reg = pd.DataFrame({c: ch.drop(columns=c).median(axis=1) for c in G.columns})
        ch = ch - reg
    return ch.abs() > thr, ch


# --------------------------------------------------------------------------------------------------- common mode
def _conc_adjusted(lx, lref, fit_d):
    """Daily residual of log(sensor-side) against a trailing fit_d-day OLS of log(sensor-side) on log(reference)
    (fitted on days d-fit_d..d-1 only): removes the known rise of the low-cost/reference ratio with concentration."""
    out = pd.Series(np.nan, index=lx.index)
    for i in range(len(lx)):
        a, b = lx.iloc[max(0, i - fit_d):i], lref.iloc[max(0, i - fit_d):i]
        m = a.notna() & b.notna()
        if m.sum() < 7 or not np.isfinite(lx.iloc[i]) or not np.isfinite(lref.iloc[i]) or b[m].std() < 1e-6:
            continue
        sl, ic = np.polyfit(b[m], a[m], 1)
        out.iloc[i] = lx.iloc[i] - (ic + sl * lref.iloc[i])
    return out


def detect_common_mode(X, ok, sensors, ref, base_d=14, thr=0.25, breadth=0.6, ind_thr=0.15, persist_d=5,
                       conc_adjust=True, fit_d=21):
    """v1: vendor/network-wide (common-mode) anomaly. For a set of sensors (one network): daily median over sensors of
    log(sensor) - log(reference) (reference = CPCB mean, else CAMS), versus its trailing base_d-day median. Alarm when
    |change| > thr AND >= breadth of the sensors individually moved > ind_thr in the same direction.
    Each alarm episode is then CLASSIFIED (needs persist_d further days, so the label is delayed):
      transient   -> network-wide anomaly (reverts within persist_d days)
      persistent  -> regime change in network response (stays shifted vs the pre-onset baseline)
    With conc_adjust (default) the 'change' is the day's network level minus a trailing 21-day fit of network level on
    reference level, so a pollution episode the reference also sees is not an alarm.
    Score = change (log ratio)."""
    Xs = X[sensors].where(ok[sensors])
    if conc_adjust:
        # daily log levels; network = median over sensors; residual vs a trailing fit on the reference level
        lref = daily(log1(ref).to_frame("r"))["r"]
        lx = daily(log1(Xs))
        lx = lx.reindex(lref.index)
        nl = lx.median(axis=1).where(lx.notna().sum(axis=1) >= 3)
        netd = _conc_adjusted(nl, lref, fit_d)
        dev = netd
        base = pd.Series(0.0, index=netd.index).where(netd.notna())
        ind = pd.DataFrame({c: _conc_adjusted(lx[c], lref, fit_d) for c in lx.columns})
        idev = ind
    else:
        lr = log1(Xs).sub(log1(ref), axis=0)
        ind = daily(lr)
        netd = ind.median(axis=1).where(ind.notna().sum(axis=1) >= 3)
        base = netd.rolling(base_d, min_periods=7).median().shift(1)
        dev = netd - base
        ib = ind.rolling(base_d, min_periods=7).median().shift(1)
        idev = ind - ib
    same = (np.sign(idev).eq(np.sign(dev), axis=0) & (idev.abs() > ind_thr)).sum(axis=1)
    frac = same / ind.notna().sum(axis=1).replace(0, np.nan)
    alarm = (dev.abs() > thr) & (frac >= breadth)
    episodes = []
    days = list(netd.index); i = 0
    while i < len(days):
        if alarm.iloc[i]:
            d0 = days[i]; b0 = base.iloc[i]
            if conc_adjust:
                # follow-up judged against the fit frozen at onset (trailing days before d0 only)
                lref_f = lref.iloc[i + 1:i + 1 + persist_d]; nl_f = nl.iloc[i + 1:i + 1 + persist_d]
                a_, b_ = nl.iloc[max(0, i - fit_d):i], lref.iloc[max(0, i - fit_d):i]
                m_ = a_.notna() & b_.notna()
                sl, ic = np.polyfit(b_[m_], a_[m_], 1)
                nxt = nl_f - (ic + sl * lref_f)
            else:
                nxt = netd.iloc[i + 1:i + 1 + persist_d] - b0
            sign = np.sign(dev.iloc[i])
            n_avail = int(nxt.notna().sum())
            held = int(((np.sign(nxt) == sign) & (nxt.abs() > thr / 2)).sum())
            if n_avail < 3:
                label = "undetermined (insufficient follow-up)"
            elif held >= max(3, n_avail - 1):
                label = "persistent: regime change in network response"
            else:
                label = "transient: network-wide anomaly"
            episodes.append({"onset_day": str(d0.date()), "change_log": round(float(dev.iloc[i]), 3),
                             "breadth": round(float(frac.iloc[i]), 2), "followup_days": n_avail,
                             "days_held": held, "label": label})
            j = i
            while j < len(days) and (alarm.iloc[j] or j < i + persist_d):
                j += 1
            i = j
        else:
            i += 1
    return alarm, dev, frac, episodes


def detect_network_hour_glitch(X, ok, sensors, ref, thr=0.5, ref_frac=0.33, min_sensors=5):
    """v1: hour-resolution common-mode glitch. The network median changes by > thr (log) from the previous hour while
    the reference (CPCB mean, else CAMS) changes by < ref_frac*thr. Score = network-median change (log)."""
    Xs = X[sensors].where(ok[sensors])
    nm = Xs.median(axis=1).where(Xs.notna().sum(axis=1) >= min_sensors)
    dn = log1(nm).diff(); dr = log1(ref).diff()
    alarm = (dn.abs() > thr) & (dr.abs() < ref_frac * thr)
    return alarm, dn


# ------------------------------------------------------------------------------------- calibration (concentration)
def rolling_calibration(x, y, window_d=7, min_pairs=72):
    """Daily-refit OLS y = a + b*x on the previous window_d days of hourly pairs, applied OUT OF SAMPLE to the next
    day. Returns (corrected concentration Series, parameter DataFrame per day: gain b, offset a, n)."""
    df = pd.DataFrame({"x": x, "y": y})
    days = df.index.floor("D").unique()
    pred = pd.Series(np.nan, index=df.index); rows = []
    for d in days:
        tr = df[(df.index >= d - pd.Timedelta(days=window_d)) & (df.index < d)].dropna()
        if len(tr) < min_pairs:
            rows.append({"day": d, "gain": np.nan, "offset": np.nan, "n": len(tr)}); continue
        b, a = np.polyfit(tr.x, tr.y, 1)
        te = (df.index >= d) & (df.index < d + pd.Timedelta(days=1))
        pred[te] = a + b * df.x[te]
        rows.append({"day": d, "gain": b, "offset": a, "n": len(tr)})
    return pred, pd.DataFrame(rows).set_index("day")


def kalman_calibration(x, y, q_gain_rel=0.01, q_off=1.0, r=None, init_days=7, scale=100.0):
    """Random-walk gain/offset Kalman filter: y_t = g_t*x_t + o_t + v_t (gain random walk sd = q_gain_rel*gain per
    hour, offset random walk variance q_off (ug/m3)^2 per hour). Initialised by OLS on the first
    init_days of pairs. At each hour the PRIOR state predicts y (out of sample), THEN the observation updates the state
    (evaluation observations never update before they are scored). Returns (corrected Series, hourly state frame)."""
    df = pd.DataFrame({"x": x, "y": y})
    pairs = df.dropna()
    if len(pairs) < 48:
        return pd.Series(np.nan, index=df.index), pd.DataFrame(index=df.index, columns=["gain", "offset"])
    t0 = pairs.index[0]
    init = pairs[pairs.index < t0 + pd.Timedelta(days=init_days)]
    g, o = np.polyfit(init.x, init.y, 1)
    resid = init.y - (o + g * init.x)
    R = float(np.var(resid)) if r is None else r
    th = np.array([g * scale, o]); P = np.diag([(0.2 * g * scale) ** 2 + 1e-6, 100.0])
    Q = np.diag([(q_gain_rel * g * scale) ** 2, q_off])
    start = t0 + pd.Timedelta(days=init_days)
    pred = np.full(len(df), np.nan); G = np.full(len(df), np.nan); O = np.full(len(df), np.nan)
    xs = df.x.to_numpy() / scale; ys = df.y.to_numpy()
    for i, t in enumerate(df.index):
        P = P + Q
        if t < start:
            continue
        if np.isfinite(xs[i]):
            h = np.array([xs[i], 1.0]); pred[i] = h @ th
            if np.isfinite(ys[i]):
                S = h @ P @ h + R; K = P @ h / S
                th = th + K * (ys[i] - h @ th); P = P - np.outer(K, h) @ P
        G[i] = th[0] / scale; O[i] = th[1]
    return pd.Series(pred, index=df.index), pd.DataFrame({"gain": G, "offset": O}, index=df.index)
