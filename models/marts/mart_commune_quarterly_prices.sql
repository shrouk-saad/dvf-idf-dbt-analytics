-- Grain: one row per commune x quarter x property type.
-- Outliers are excluded from the KPIs; medians are used because property prices
-- are heavily right-skewed.
select
    f.code_commune,
    c.commune_name,
    c.departement_name,
    f.mutation_quarter,
    f.property_type,
    count(*)                                  as sales_count,
    round(median(f.price_per_m2), 0)          as median_price_per_m2,
    round(median(f.price_eur), 0)             as median_price_eur,
    round(median(f.surface_m2), 1)            as median_surface_m2
from {{ ref('fct_residential_sales') }} f
join {{ ref('dim_communes') }} c using (code_commune)
where not f.is_price_outlier
group by all
