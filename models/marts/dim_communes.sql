-- Grain: one row per commune (INSEE code) present in the data.
with communes as (
    select
        code_commune,
        -- a few communes were renamed over the period: keep the most recent name
        max_by(nom_commune, mutation_date)  as commune_name,
        any_value(code_departement)         as code_departement
    from {{ ref('stg_dvf__mutation_lines') }}
    group by code_commune
)

select
    c.code_commune,
    c.commune_name,
    c.code_departement,
    d.nom_departement as departement_name
from communes c
left join {{ ref('idf_departements') }} d
    on c.code_departement = d.code_departement
