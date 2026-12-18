"""Configuration of the SYNTHETIC financial ledger. Nothing here describes real Olist data."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, timedelta

CATEGORIES = ("electronics", "fashion", "home", "beauty", "toys", "grocery")
CATEGORY_WEIGHTS = (0.18, 0.24, 0.20, 0.14, 0.10, 0.14)
# typical (median) price in currency units, typical discount rate, typical cost-to-net ratio per category
CATEGORY_PRICE = {"electronics": 220.0, "fashion": 60.0, "home": 95.0, "beauty": 35.0, "toys": 45.0, "grocery": 18.0}
CATEGORY_DISCOUNT = {"electronics": 0.05, "fashion": 0.10, "home": 0.07, "beauty": 0.09, "toys": 0.08, "grocery": 0.03}
CATEGORY_COST_RATIO = {"electronics": 0.78, "fashion": 0.50, "home": 0.62, "beauty": 0.45, "toys": 0.58, "grocery": 0.82}
CHANNELS = ("web", "app", "marketplace")
SHIPPING_CENTS = (0, 990, 1490, 1990)
PROMO_MONTH = 11  # November: legitimately higher discounts across all categories

ANOMALY_TYPES = ("duplicate_refund", "refund_above_eligible", "missing_settlement",
                 "duplicate_settlement_id", "unusual_discount", "implausible_cost")


@dataclass(frozen=True)
class SimConfig:
    seed: int = 42
    n_orders: int = 20_000
    start_date: date = date(2024, 1, 1)
    n_days: int = 365
    settlement_grace_days: int = 3          # snapshot ("as of") date = last order date + this
    cancel_rate: float = 0.04
    refund_rate: float = 0.06
    # injection rates, as a fraction of orders (scaled by anomaly_rate_scale)
    rate_duplicate_refund: float = 0.004
    rate_refund_above_eligible: float = 0.004
    rate_missing_settlement: float = 0.006
    rate_duplicate_settlement_id: float = 0.004
    rate_unusual_discount: float = 0.006
    rate_implausible_cost: float = 0.006
    anomaly_rate_scale: float = 1.0
    # 1.0 = injected values are far from normal; smaller values move them toward normal (subtler, harder anomalies)
    injection_severity: float = 1.0
    # legitimate look-alikes (scaled by confuser_scale): clearance discounts, loss-leaders, same-amount refunds
    legit_clearance_rate: float = 0.015
    legit_loss_leader_rate: float = 0.015
    legit_same_amount_refund_share: float = 0.35
    confuser_scale: float = 1.0

    @property
    def as_of_date(self) -> date:
        return self.start_date + timedelta(days=self.n_days - 1 + self.settlement_grace_days)

    def injection_count(self, anomaly_type: str) -> int:
        rate = getattr(self, f"rate_{anomaly_type}") * self.anomaly_rate_scale
        return int(round(rate * self.n_orders)) if rate > 0 else 0

    def with_(self, **kw) -> "SimConfig":
        return replace(self, **kw)

    def describe(self) -> dict:
        d = {k: (v.isoformat() if isinstance(v, date) else v) for k, v in self.__dict__.items()}
        d["as_of_date"] = self.as_of_date.isoformat()
        d["injection_counts"] = {t: self.injection_count(t) for t in ANOMALY_TYPES}
        return d
