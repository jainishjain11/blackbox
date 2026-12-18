import math

import numpy as np
import pandas as pd
import pytest

from blackbox.analysis import stats as S


def test_iqr_fences_known_values():
    f = S.iqr_fences([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 100])
    assert f["q1"] == 3.5 and f["q3"] == 8.5 and f["iqr"] == 5.0
    assert f["upper"] == 16.0 and f["lower"] == -4.0
    assert S.iqr_fences([1, np.nan, 3, 5])["q1"] == 2.0  # NaN ignored


def test_iqr_fences_empty_raises():
    with pytest.raises(ValueError):
        S.iqr_fences([np.nan])


def test_robust_z_flags_outlier_and_is_resistant_to_it():
    x = [1, 2, 3, 4, 100]
    z = S.robust_zscores(x)
    assert z[-1] > 3.5 and abs(z[2]) < 1e-12  # median item scores 0
    z_without = S.robust_zscores([1, 2, 3, 4])
    assert z[0] == pytest.approx(0.6745 * (1 - 3) / 1.0)  # MAD of [1,2,3,4,100] is 1
    assert np.isfinite(z_without).all()


def test_robust_z_zero_mad_uses_floor_and_never_divides_by_zero():
    x = [0, 0, 0, 0, 0, 0, 5]  # median 0, MAD 0
    z_nofloor = S.robust_zscores(x)
    assert z_nofloor[0] == 0.0 and np.isinf(z_nofloor[-1])
    z_floor = S.robust_zscores(x, floor=1.0)
    assert np.isfinite(z_floor).all() and z_floor[-1] == pytest.approx(0.6745 * 5)


def test_wilson_interval_reference_values():
    lo, hi = S.wilson_interval(5, 10)
    assert lo == pytest.approx(0.2366, abs=1e-3) and hi == pytest.approx(0.7634, abs=1e-3)
    lo0, hi0 = S.wilson_interval(0, 50)
    assert lo0 == pytest.approx(0.0, abs=1e-12) and 0 < hi0 < 0.1
    assert all(math.isnan(v) for v in S.wilson_interval(0, 0))


def test_wilson_interval_narrows_with_n_and_contains_p():
    w_small = S.wilson_interval(3, 30); w_big = S.wilson_interval(300, 3000)
    assert (w_big[1] - w_big[0]) < (w_small[1] - w_small[0])
    assert w_small[0] < 0.1 < w_small[1] and w_big[0] < 0.1 < w_big[1]


def test_shrinkage_pulls_small_samples_toward_prior_more_than_large():
    prior = 0.01
    small = S.shrunk_rate(3, 10, prior); large = S.shrunk_rate(300, 1000, prior)
    assert abs(small - prior) < abs(0.3 - prior) and small < 0.3
    assert abs(large - 0.3) < abs(small - 0.3)


def test_benjamini_hochberg_textbook_example():
    p = [0.001, 0.008, 0.039, 0.041, 0.042, 0.06, 0.074, 0.205, 0.212, 0.216]
    rej = S.benjamini_hochberg(p, q=0.05)
    assert rej.tolist() == [True, True, False, False, False, False, False, False, False, False]
    assert S.benjamini_hochberg([], 0.05).size == 0
    assert not S.benjamini_hochberg([0.9, 0.8]).any()


def test_trailing_baseline_excludes_current_point():
    s = pd.Series([10, 10, 10, 10, 50.0])
    df = S.trailing_baseline(s, window=3, min_periods=3)
    assert df["z"].iloc[:3].isna().all()          # not enough history
    assert df["baseline_mean"].iloc[4] == 10.0    # the 50 is NOT in its own baseline
    s2 = pd.Series([10, 11, 9, 10, 40.0])
    assert S.trailing_baseline(s2)["z"].iloc[4] > 10


def test_binomial_tail_matches_hand_computation():
    # P(X>=2), n=3, p=0.5 -> 3/8 + 1/8 = 0.5
    assert S.binomial_upper_tail_pvalue(2, 3, 0.5) == pytest.approx(0.5)
    assert S.binomial_upper_tail_pvalue(0, 10, 0.2) == pytest.approx(1.0)
    assert S.binomial_upper_tail_pvalue(1, 10, 0.0) == pytest.approx(0.0)


def test_peer_rate_test_gating_and_leave_one_out():
    rows = [("A", f"s{i}", 100, 1) for i in range(9)] + [("A", "hot", 100, 20)]
    rows += [("B", "b1", 100, 50), ("B", "b2", 100, 1)]            # group B has only 2 peers: not tested
    rows += [("A", "tiny", 5, 5)]                                   # below min_n: not tested
    df = pd.DataFrame(rows, columns=["g", "id", "n", "k"])
    out = S.peer_rate_test(df, "g", "k", "n", min_n=30, min_peers=5).set_index("id")
    assert out.loc["hot", "tested"] and out.loc["hot", "flagged"]
    assert out.loc["hot", "peer_rate"] == pytest.approx((9 + 0.5) / (900 + 1))   # leave-one-out + Jeffreys correction
    assert not out.loc["s0", "flagged"]
    assert not out.loc["b1", "tested"] and not out.loc["b1", "flagged"]
    assert not out.loc["tiny", "tested"]
    assert out.loc["hot", "shrunk_rate"] < out.loc["hot", "k"] / out.loc["hot", "n"]


def test_peer_rate_test_with_no_eligible_rows_does_not_crash():
    df = pd.DataFrame({"g": ["A", "A"], "n": [3, 4], "k": [1, 1]})
    out = S.peer_rate_test(df, "g", "k", "n")
    assert not out["tested"].any() and not out["flagged"].any()


def test_zero_event_peers_do_not_make_one_event_infinitely_surprising():
    """Regression: with peers at exactly 0 events, an unregularised null (p0 = 0) gives p = 0 for ANY single event,
    flagging a seller with 1 cancellation in 40 orders. The regularised null must not do that."""
    rows = [("A", f"s{i}", 100, 0) for i in range(9)] + [("A", "one_event", 40, 1)]
    out = S.peer_rate_test(pd.DataFrame(rows, columns=["g", "id", "n", "k"]), "g", "k", "n").set_index("id")
    p0 = 0.5 / 901                                            # regularised peer rate: (0 + 0.5) / (900 + 1)
    assert out.loc["one_event", "p_value"] == pytest.approx(1 - (1 - p0) ** 40)   # = 0.02196, hand computed; strictly > 0
    assert out.loc["one_event", "p_value"] > 0
    assert not out.loc["one_event", "flagged"]               # 0.022 is not significant after BH control over 10 tests
    assert (out.loc[out["tested"], "peer_rate"] > 0).all()
