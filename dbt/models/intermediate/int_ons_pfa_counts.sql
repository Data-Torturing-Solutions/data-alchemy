-- ONS Table P1 counts for our police force area, by comparison group (components only, so they sum
-- to the published total), plus the published total itself.
with p1 as (
    select o.offence_group, o.value, o.marker, o.period_start, o.period_end, g.comparison_group,
           g.is_component_of_total
    from {{ ref('stg_ons_prc') }} o
    join {{ ref('ons_offence_groups') }} g on g.ons_offence_group = o.offence_group
    where o.table_id = 'P1' and o.measure = 'count' and o.pfa_code = '{{ var("pfa_code") }}'
)
select comparison_group, sum(value) as ons_count, min(period_start) as period_start,
       max(period_end) as period_end, string_agg(offence_group, ' + ' order by offence_group) as ons_offence_groups
from p1
where is_component_of_total or comparison_group = 'total'
group by comparison_group
