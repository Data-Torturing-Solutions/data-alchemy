-- MoJ knife / offensive weapon offences resulting in a caution or sentence, by police force area and
-- year ending June, with the population implied by count / rate (a consistency check on the table).
with w as (
    pivot {{ ref('stg_moj_table_4') }}
    on measure in ('offences', 'rate_per_100k')
    using first(value) as value, first(marker) as marker
    group by area_name, area_key, area_level, year_label, period_start, period_end
)
select
    area_name, area_key, area_level, year_label, period_start, period_end,
    offences_value as offences,
    rate_per_100k_value as rate_per_100k,
    rate_per_100k_marker as rate_marker,
    case when rate_per_100k_value > 0 then round(offences_value / rate_per_100k_value * 100000) end
        as implied_population
from w
order by area_key, period_end
