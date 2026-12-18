-- Grain: one row per mutation (property transaction).
-- valeur_fonciere is repeated on every line of a mutation in DVF, so it is
-- taken once (any_value) and never summed across lines.
select
    id_mutation,
    min(mutation_date)                                              as mutation_date,
    any_value(nature_mutation)                                      as nature_mutation,
    any_value(property_value_eur)                                   as property_value_eur,
    min(code_commune)                                               as code_commune,
    count(distinct code_commune)                                    as commune_count,
    count(*)                                                        as line_count,
    count(distinct parcel_id)                                       as parcel_count,
    count(case when local_type = 'Appartement' then 1 end)          as apartment_lines,
    count(case when local_type = 'Maison' then 1 end)               as house_lines,
    count(case when local_type = 'Dépendance' then 1 end)           as outbuilding_lines,
    count(case when local_type like 'Local industriel%' then 1 end) as commercial_lines,
    sum(case when local_type in ('Appartement', 'Maison') then built_surface_m2 end)
                                                                    as dwelling_surface_m2,
    max(case when local_type in ('Appartement', 'Maison') then main_rooms end)
                                                                    as main_rooms,
    max(case when local_type in ('Appartement', 'Maison') then local_type end)
                                                                    as dwelling_type
from {{ ref('stg_dvf__mutation_lines') }}
group by id_mutation
