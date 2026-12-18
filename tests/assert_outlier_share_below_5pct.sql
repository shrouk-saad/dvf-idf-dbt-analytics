-- Guardrail: if more than 5% of sales were flagged as outliers, the bounds or
-- the upstream filters would need to be reviewed.
select count(case when is_price_outlier then 1 end) * 1.0 / count(*) as outlier_share
from {{ ref('fct_residential_sales') }}
having count(case when is_price_outlier then 1 end) * 1.0 / count(*) > 0.05
