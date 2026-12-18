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
    count(*) filter (where local_type = 'Appartement')              as apartment_lines,
    count(*) filter (where local_type = 'Maison')                   as house_lines,
    count(*) filter (where local_type = 'Dépendance')               as outbuilding_lines,
    count(*) filter (where local_type like 'Local industriel%')     as commercial_lines,
    sum(built_surface_m2) filter (where local_type in ('Appartement', 'Maison'))
                                                                    as dwelling_surface_m2,
    max(main_rooms) filter (where local_type in ('Appartement', 'Maison'))
                                                                    as main_rooms,
    max(local_type) filter (where local_type in ('Appartement', 'Maison'))
                                                                    as dwelling_type
from {{ ref('stg_dvf__mutation_lines') }}
group by id_mutation
