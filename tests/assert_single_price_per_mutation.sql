-- DVF repeats the transaction value on each line. If a mutation ever carried two
-- different values, taking one of them in int_dvf__mutations would be wrong.
select id_mutation
from {{ ref('stg_dvf__mutation_lines') }}
group by id_mutation
having count(distinct property_value_eur) > 1
