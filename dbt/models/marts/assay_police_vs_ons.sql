-- police.uk counts vs ONS police recorded crime for the same force area, by comparison group.
-- Three police.uk views, from naive to aligned:
--   raw_all_rows      every police.uk row we landed in the window, any month, incl. anti-social behaviour
--   period_aligned    only months in the ONS reference year, still incl. ASB
--   aligned           ONS months, excluding ASB (not a crime), mapped to ONS offence groups
with police as (
    select comparison_group, count(*) as aligned
    from {{ ref('int_police_crimes_aligned') }}
    where in_ons_period and in_ons_total
    group by comparison_group
), totals as (
    select
        'total' as comparison_group,
        (select count(*) from {{ ref('int_police_crimes_aligned') }}) as raw_all_rows,
        (select count(*) from {{ ref('int_police_crimes_aligned') }} where in_ons_period) as period_aligned,
        (select count(*) from {{ ref('int_police_crimes_aligned') }} where in_ons_period and in_ons_total) as aligned
), groups as (
    select comparison_group, null::bigint as raw_all_rows, null::bigint as period_aligned, aligned from police
    union all
    select * from totals
)
select
    o.comparison_group,
    o.ons_offence_groups,
    o.period_start,
    o.period_end,
    o.ons_count,
    g.raw_all_rows,
    g.period_aligned,
    coalesce(g.aligned, 0) as police_uk_aligned,
    coalesce(g.aligned, 0) - o.ons_count as difference,
    round(100.0 * (coalesce(g.aligned, 0) - o.ons_count) / nullif(o.ons_count, 0), 2) as pct_difference
from {{ ref('int_ons_pfa_counts') }} o
left join groups g using (comparison_group)
order by o.comparison_group = 'total' desc, o.ons_count desc
