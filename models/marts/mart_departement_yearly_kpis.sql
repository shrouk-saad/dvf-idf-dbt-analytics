-- Grain: one row per departement x year x property type. Feeds the dashboard.
with yearly as (
    select
        c.code_departement,
        c.departement_name,
        f.mutation_year,
        f.property_type,
        count(*)                              as sales_count,
        round(median(f.price_per_m2), 0)      as median_price_per_m2,
        round(median(f.price_eur), 0)         as median_price_eur
    from {{ ref('fct_residential_sales') }} f
    join {{ ref('dim_communes') }} c using (code_commune)
    where not f.is_price_outlier
    group by all
)

select
    *,
    round(100.0 * (median_price_per_m2 / lag(median_price_per_m2) over (
        partition by code_departement, property_type order by mutation_year) - 1), 1)
        as price_per_m2_yoy_pct,
    round(100.0 * (sales_count::double / lag(sales_count) over (
        partition by code_departement, property_type order by mutation_year) - 1), 1)
        as sales_count_yoy_pct
from yearly
