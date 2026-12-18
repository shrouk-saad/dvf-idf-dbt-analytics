-- Reconciliation: every line of the source must land in exactly one mutation,
-- and no mutation may be created or lost between staging and intermediate.
with staging as (
    select count(*) as lines, count(distinct id_mutation) as mutations
    from {{ ref('stg_dvf__mutation_lines') }}
),
intermediate as (
    select sum(line_count) as lines, count(*) as mutations
    from {{ ref('int_dvf__mutations') }}
)
select *
from staging s, intermediate i
where s.lines <> i.lines or s.mutations <> i.mutations
