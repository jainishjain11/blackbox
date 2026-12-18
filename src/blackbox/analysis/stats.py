"""Small, dependency-light statistical building blocks (all pure functions, unit-tested).

Conventional constants used as defaults, none tuned to any data set:
  IQR multiplier 1.5 (Tukey fences); robust-z cutoff 3.5 (Iglewicz & Hoaglin); Wilson z = 1.96 (95%);
  false-discovery rate q = 0.05 (Benjamini-Hochberg).
"""
from __future__ import annotations

import math
from typing import Optional, Sequence

import numpy as np
import pandas as pd
from scipy import stats as sps

MAD_TO_SIGMA = 0.6745  # consistent scale factor so that robust z ~ N(0,1) for normal data


def iqr_fences(values: Sequence[float], k: float = 1.5) -> dict:
    """Tukey fences. Returns q1, q3, iqr, lower, upper. NaNs are ignored."""
    x = np.asarray(pd.Series(values).dropna(), dtype=float)
    if x.size == 0:
        raise ValueError("no values")
    q1, q3 = np.percentile(x, [25, 75])
    iqr = q3 - q1
    return {"q1": float(q1), "q3": float(q3), "iqr": float(iqr), "lower": float(q1 - k * iqr), "upper": float(q3 + k * iqr)}


def robust_zscores(values: Sequence[float], floor: float = 0.0) -> np.ndarray:
    """0.6745 * (x - median) / max(MAD, floor). With MAD = 0 and floor = 0 the score is 0 where x == median, else +/-inf."""
    x = np.asarray(values, dtype=float)
    med = np.nanmedian(x)
    mad = np.nanmedian(np.abs(x - med))
    scale = max(mad, floor)
    with np.errstate(divide="ignore", invalid="ignore"):
        z = MAD_TO_SIGMA * (x - med) / scale
    z[(x == med) & (scale == 0)] = 0.0
    return z


def wilson_interval(k: int, n: int, z: float = 1.96) -> tuple:
    """Wilson score interval for a proportion. Returns (lower, upper) as fractions."""
    if n <= 0:
        return (float("nan"), float("nan"))
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (centre - half, centre + half)


def shrunk_rate(k: float, n: float, prior_rate: float, prior_weight: float = 20.0) -> float:
    """Posterior-mean style shrinkage: (k + m*p0) / (n + m). Pulls small samples toward the peer rate."""
    return (k + prior_weight * prior_rate) / (n + prior_weight)


def benjamini_hochberg(p_values: Sequence[float], q: float = 0.05) -> np.ndarray:
    """Boolean array: which hypotheses are rejected at false-discovery rate q (BH step-up)."""
    p = np.asarray(p_values, dtype=float)
    m = p.size
    if m == 0:
        return np.zeros(0, dtype=bool)
    order = np.argsort(p)
    thresh = q * (np.arange(1, m + 1) / m)
    passed = p[order] <= thresh
    reject = np.zeros(m, dtype=bool)
    if passed.any():
        cutoff = np.max(np.nonzero(passed)[0])
        reject[order[: cutoff + 1]] = True
    return reject


def trailing_baseline(series: pd.Series, window: int = 3, min_periods: int = 3) -> pd.DataFrame:
    """Compare each point with the mean/std of the PRECEDING `window` points (the current point is excluded,
    so an anomaly cannot hide inside its own baseline). z is NaN until `min_periods` baseline points exist."""
    prior = series.shift(1)
    base_mean = prior.rolling(window, min_periods=min_periods).mean()
    base_std = prior.rolling(window, min_periods=min_periods).std(ddof=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        z = (series - base_mean) / base_std
    return pd.DataFrame({"value": series, "baseline_mean": base_mean, "baseline_std": base_std, "z": z})


def binomial_upper_tail_pvalue(k: int, n: int, p0: float) -> float:
    """P(X >= k) for X ~ Binomial(n, p0). p0 is clipped away from 0/1 only at the boundary of the support."""
    if n <= 0:
        return 1.0
    return float(sps.binom.sf(k - 1, n, min(max(p0, 0.0), 1.0)))


def peer_rate_test(df: pd.DataFrame, group_col: str, k_col: str, n_col: str, min_n: int = 30,
                   min_peers: int = 5, q: float = 0.05, prior_weight: float = 20.0) -> pd.DataFrame:
    """Leave-one-out peer test of event rates.

    For each entity with n >= min_n in a group that has >= min_peers such entities, the null rate is the regularised pooled
    rate of its PEERS (the entity itself excluded; see the Jeffreys correction below). The one-sided binomial p-value asks "is this entity's event
    count surprisingly high for its size, given its peers?". Benjamini-Hochberg controls the false-discovery rate
    across all tested entities. Entities in thin groups/samples are returned as not tested.
    """
    out = df.copy()
    out["tested"] = False
    out["peer_rate"] = np.nan
    out["p_value"] = np.nan
    out["shrunk_rate"] = np.nan
    eligible = out[n_col] >= min_n
    sizes = out[eligible].groupby(group_col)[n_col].transform("size")
    ok = pd.Series(False, index=out.index)
    ok.loc[sizes.index] = sizes >= min_peers
    out.loc[ok, "tested"] = True
    grp_k = out[ok].groupby(group_col)[k_col].transform("sum")
    grp_n = out[ok].groupby(group_col)[n_col].transform("sum")
    peer_k, peer_n = grp_k - out.loc[ok, k_col], grp_n - out.loc[ok, n_col]
    # Jeffreys-style regularisation: a pooled peer rate of exactly 0 (or 1) cannot be inferred from a finite sample,
    # and p0 = 0 would make a single event "infinitely surprising". (k + 0.5) / (n + 1) keeps p0 strictly inside (0, 1).
    out.loc[ok, "peer_rate"] = (peer_k + 0.5) / (peer_n + 1.0)
    out.loc[ok, "p_value"] = [binomial_upper_tail_pvalue(int(k), int(n), float(p))
                              for k, n, p in zip(out.loc[ok, k_col], out.loc[ok, n_col], out.loc[ok, "peer_rate"])]
    out.loc[ok, "shrunk_rate"] = [shrunk_rate(k, n, p, prior_weight)
                                  for k, n, p in zip(out.loc[ok, k_col], out.loc[ok, n_col], out.loc[ok, "peer_rate"])]
    out["flagged"] = False
    if ok.any():
        out.loc[ok, "flagged"] = benjamini_hochberg(out.loc[ok, "p_value"].to_numpy(), q)
    return out
