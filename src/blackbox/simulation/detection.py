"""Detection rules over the synthetic ledger. They read ONLY the ledger tables, never `sim_anomaly_labels`.

Every threshold is a parameter. Defaults are conventional or derived from the data being scanned (e.g. the
settlement-lag cutoff is the P95 of observed lags), and were fixed BEFORE evaluation: they are not tuned on labels.
"""
from __future__ import annotations

import statistics
import time
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Optional

import pandas as pd
import psycopg


@dataclass(frozen=True)
class DetectionParams:
    dup_window_days: int = 7             # a refund repeating (order, amount) within this many days is a duplicate candidate
    dup_use_item_ref: bool = False       # ablation: also require the same item_ref (often missing/unreliable in practice)
    refund_tolerance: float = 0.01       # one centavo-equivalent
    lag_quantile: float = 0.95           # settlement considered overdue beyond this quantile of observed lags
    z_cutoff: float = 3.5                # Iglewicz-Hoaglin robust-z convention
    discount_mad_floor: float = 0.005    # MAD floors so tight peer groups do not explode the score
    cost_mad_floor: float = 0.02


@dataclass(frozen=True)
class Rule:
    name: str
    entity_table: str
    anomaly_type: str
    sql: str


def _dup_refund_sql(use_item_ref: bool) -> str:
    part = "f.order_id, f.item_ref, f.refund_amount" if use_item_ref else "f.order_id, f.refund_amount"
    return f"""
with r as (select f.refund_id, f.refund_amount, f.refund_date,
                  lag(f.refund_date) over (partition by {part} order by f.refund_date, f.refund_id) as prev_date
           from simulation.sim_refunds f)
select refund_id as record_id, refund_amount as exposure,
       'Same amount (' || refund_amount::text || ') as an earlier refund on this order, ' || (refund_date - prev_date)::text
         || ' day(s) earlier (window ' || %(dup_window_days)s::int::text || ' days)' as detail
from r where prev_date is not null and refund_date - prev_date <= %(dup_window_days)s"""


REFUND_OVER_SQL = """
with r as (select f.refund_id, f.refund_amount, o.net_amount + o.shipping_amount as eligible,
                  coalesce(sum(f.refund_amount) over (partition by f.order_id order by f.refund_date, f.refund_id
                           rows between unbounded preceding and 1 preceding), 0) as prior
           from simulation.sim_refunds f join simulation.sim_orders o using (order_id))
select refund_id as record_id, (refund_amount + prior - eligible) as exposure,
       'Refund ' || refund_amount::text || ' exceeds the eligible remainder ' || (eligible - prior)::text
         || ' (eligible ' || eligible::text || ', already refunded ' || prior::text || ')' as detail
from r where refund_amount > eligible - prior + %(refund_tolerance)s"""

MISSING_SETTLEMENT_SQL = """
with meta as (select value::date as as_of from simulation.sim_run_metadata where key = 'as_of_date'),
first_settle as (select order_id, min(settled_date) as sd from simulation.sim_settlements group by order_id),
lags as (select fs.sd - p.paid_date as lag_days from first_settle fs join simulation.sim_payments p using (order_id)),
cut as (select ceil(percentile_cont(%(lag_quantile)s) within group (order by lag_days))::int as lag_cut from lags)
select p.order_id as record_id, p.amount as exposure,
       'Paid ' || p.paid_date::text || '; no settlement row after the ' || cut.lag_cut::text || '-day lag cutoff (as of ' || meta.as_of::text || ')' as detail
from simulation.sim_payments p, meta, cut
where p.paid_date + cut.lag_cut < meta.as_of
  and not exists (select 1 from simulation.sim_settlements s where s.order_id = p.order_id)"""

DUP_SETTLEMENT_SQL = """
with d as (select settlement_row_id, settlement_id, net_amount,
                  row_number() over (partition by settlement_id order by settlement_row_id) as occurrence
           from simulation.sim_settlements)
select settlement_row_id::text as record_id, net_amount as exposure,
       'settlement_id ' || settlement_id || ' appears again (occurrence ' || occurrence::text || ')' as detail
from d where occurrence > 1"""

DISCOUNT_SQL = """
with base as (select order_id, category, date_trunc('month', order_date)::date as m,
                     discount_rate::float8 as x, list_price::float8 as lp
              from simulation.sim_orders where status = 'paid' and net_amount > 0),
med as (select category, m, percentile_cont(0.5) within group (order by x) as med from base group by category, m),
dev as (select b.category, b.m, abs(b.x - med.med) as d from base b join med using (category, m)),
mad as (select category, m, percentile_cont(0.5) within group (order by d) as mad from dev group by category, m)
select b.order_id as record_id, ((b.x - med.med) * b.lp)::numeric(14,4) as exposure,
       'Discount rate ' || round(b.x::numeric, 4)::text || ' vs peer median ' || round(med.med::numeric, 4)::text
         || ' (' || b.category || ', ' || to_char(b.m, 'YYYY-MM') || '); robust z '
         || round((0.6745 * (b.x - med.med) / greatest(mad.mad, %(discount_mad_floor)s::float8))::numeric, 1)::text as detail
from base b join med using (category, m) join mad using (category, m)
where 0.6745 * (b.x - med.med) / greatest(mad.mad, %(discount_mad_floor)s) > %(z_cutoff)s"""

COST_SQL = """
with base as (select order_id, category, (cost_amount / net_amount)::float8 as x, net_amount::float8 as net
              from simulation.sim_orders where status = 'paid' and net_amount > 0),
med as (select category, percentile_cont(0.5) within group (order by x) as med from base group by category),
dev as (select b.category, abs(b.x - med.med) as d from base b join med using (category)),
mad as (select category, percentile_cont(0.5) within group (order by d) as mad from dev group by category)
select b.order_id as record_id, ((b.x - med.med) * b.net)::numeric(14,4) as exposure,
       'Cost is ' || round(b.x::numeric, 3)::text || 'x net amount vs peer median ' || round(med.med::numeric, 3)::text
         || ' (' || b.category || '); robust z '
         || round((0.6745 * (b.x - med.med) / greatest(mad.mad, %(cost_mad_floor)s::float8))::numeric, 1)::text as detail
from base b join med using (category) join mad using (category)
where 0.6745 * (b.x - med.med) / greatest(mad.mad, %(cost_mad_floor)s) > %(z_cutoff)s"""


def build_rules(params: DetectionParams) -> list:
    """Rules in PRECEDENCE order: when one record is flagged by several, its exposure is counted once, under the first."""
    return [
        Rule("duplicate_settlement_id", "sim_settlements", "duplicate_settlement_id", DUP_SETTLEMENT_SQL),
        Rule("duplicate_refund", "sim_refunds", "duplicate_refund", _dup_refund_sql(params.dup_use_item_ref)),
        Rule("refund_above_eligible", "sim_refunds", "refund_above_eligible", REFUND_OVER_SQL),
        Rule("missing_settlement", "sim_orders", "missing_settlement", MISSING_SETTLEMENT_SQL),
        Rule("unusual_discount", "sim_orders", "unusual_discount", DISCOUNT_SQL),
        Rule("implausible_cost", "sim_orders", "implausible_cost", COST_SQL),
    ]


@dataclass
class RuleResult:
    rule: Rule
    flagged: pd.DataFrame            # record_id, exposure_cents, detail
    seconds: float
    seconds_all: list = field(default_factory=list)


def _cents(v) -> int:
    return int((Decimal(str(v)) * 100).to_integral_value())


def run_rules(conn: psycopg.Connection, params: Optional[DetectionParams] = None, repeats: int = 1) -> dict:
    params = params or DetectionParams()
    values = {k: v for k, v in params.__dict__.items()}
    out = {}
    for rule in build_rules(params):
        times, rows = [], []
        for _ in range(max(1, repeats)):
            t0 = time.perf_counter()
            rows = conn.execute(rule.sql, values).fetchall()
            times.append(time.perf_counter() - t0)
        conn.commit()
        df = pd.DataFrame([(r[0], _cents(r[1]), r[2]) for r in rows], columns=["record_id", "exposure_cents", "detail"])
        out[rule.name] = RuleResult(rule, df, statistics.median(times), times)
    return out
