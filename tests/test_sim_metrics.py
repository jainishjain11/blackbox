import math

import pytest

from blackbox.simulation.evaluation import _agg, confusion_metrics, ratio


def test_confusion_metrics_hand_computed():
    m = confusion_metrics(tp=8, fp=2, fn=4, tn=86)
    assert m["precision"] == pytest.approx(0.8) and m["recall"] == pytest.approx(8 / 12)
    assert m["f1"] == pytest.approx(2 * 0.8 * (8 / 12) / (0.8 + 8 / 12))
    assert m["fpr"] == pytest.approx(2 / 88)


def test_perfect_and_empty_cases_are_not_silently_zero_or_one():
    perfect = confusion_metrics(5, 0, 0, 95)
    assert perfect["precision"] == perfect["recall"] == perfect["f1"] == 1.0 and perfect["fpr"] == 0.0
    nothing_flagged = confusion_metrics(0, 0, 3, 97)
    assert nothing_flagged["precision"] is None          # undefined, not 0 and not 1
    assert nothing_flagged["recall"] == 0.0 and nothing_flagged["f1"] is None
    no_positives = confusion_metrics(0, 2, 0, 98)
    assert no_positives["recall"] is None and no_positives["fpr"] == pytest.approx(0.02)
    assert ratio(1, 0) is None


def test_aggregate_ignores_undefined_values():
    a = _agg([0.5, None, 1.0, float("nan")])
    assert a["mean"] == pytest.approx(0.75) and a["min"] == 0.5 and a["max"] == 1.0 and a["n"] == 2
    assert _agg([None])["mean"] is None
