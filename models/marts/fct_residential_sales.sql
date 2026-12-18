-- Grain: one row per "simple" residential sale, i.e. a mutation that is
--   * a standard sale (nature 'Vente'),
--   * of exactly one dwelling (one apartment or one house line),
--   * located in a single commune,
--   * with a positive price and a positive built surface.
-- Outbuildings (parking, cellar) are allowed: they are part of most Paris sales.
-- Mixed or multi-dwelling transactions are excluded because DVF only gives one
-- price for the whole transaction, so a price per m2 would be meaningless.
select
    id_mutation,
    mutation_date,
    date_trunc('quarter', mutation_date)::date                  as mutation_quarter,
    year(mutation_date)                                          as mutation_year,
    code_commune,
    dwelling_type                                                as property_type,
    main_rooms,
    dwelling_surface_m2                                          as surface_m2,
    property_value_eur                                           as price_eur,
    round(property_value_eur / dwelling_surface_m2, 2)           as price_per_m2,
    outbuilding_lines > 0                                        as has_outbuilding,
    property_value_eur / dwelling_surface_m2
        not between {{ var('min_price_per_m2') }} and {{ var('max_price_per_m2') }}
                                                                 as is_price_outlier
from {{ ref('int_dvf__mutations') }}
where nature_mutation = 'Vente'
  and apartment_lines + house_lines = 1
  and commercial_lines = 0
  and commune_count = 1
  and property_value_eur > 0
  and dwelling_surface_m2 > 0
