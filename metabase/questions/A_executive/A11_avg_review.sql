-- question_id: A11_avg_review
-- title: Average review score
-- description: Mean of each order's latest review score (1-5).
-- visualization: scalar
-- variables: start_date, end_date, customer_state
-- metrics: M_AVG_REVIEW
-- sources: marts.mart_monthly_kpis
-- evidence_class: observed
-- caveats: Reviews can precede delivery. An association with delivery or category, not a cause.
select round(sum(review_score_sum)::numeric / nullif(sum(reviewed_orders), 0), 3) as avg_review_score
from marts.mart_monthly_kpis
where 1 = 1
  [[and purchase_month >= date_trunc('month', {{start_date}}::date)]]
  [[and purchase_month <= date_trunc('month', {{end_date}}::date)]]
  [[and customer_state = {{customer_state}}]]
