-- Grain: one row per raw DVF line.
-- The source has no line identifier, and some lines are byte-for-byte identical
-- (e.g. two identical parking spaces sold together), so a deterministic line
-- number is added inside each mutation instead of deleting duplicates.
with source as (
    -- the file name is technical metadata, not part of the business record
    select * exclude (filename) from {{ source('dvf', 'geo_dvf') }}
),

typed as (
    select
        id_mutation,
        cast(date_mutation as date)                         as mutation_date,
        nature_mutation,
        cast(valeur_fonciere as double)                     as property_value_eur,
        numero_disposition                                  as disposition_number,
        code_commune,
        nom_commune,
        code_departement,
        code_postal,
        id_parcelle                                         as parcel_id,
        type_local                                          as local_type,
        cast(surface_reelle_bati as double)                 as built_surface_m2,
        cast(nombre_pieces_principales as integer)          as main_rooms,
        cast(surface_terrain as double)                     as land_surface_m2,
        cast(nombre_lots as integer)                        as lot_count,
        cast(longitude as double)                           as longitude,
        cast(latitude as double)                            as latitude,
        -- hash of the full raw record (NULLs kept distinct), see macros/cross_db.sql
        {{ row_hash('source') }}                            as line_hash
    from source
)

select
    id_mutation || '-' || row_number() over (
        partition by id_mutation order by line_hash
    )                                                       as mutation_line_id,
    * exclude (line_hash),
    count(*) over (partition by id_mutation, line_hash) > 1 as is_identical_line
from typed
