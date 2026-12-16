-- police.uk crimes with the definitional alignment to ONS police recorded crime.
select
    c.*,
    m.police_category_label,
    m.comparison_group,
    m.in_ons_total,
    (c.month between p.period_start and p.period_end) as in_ons_period
from {{ ref('stg_police_crimes') }} c
left join {{ ref('police_category_map') }} m using (police_category)
cross join (
    select min(period_start) as period_start, max(period_end) as period_end
    from {{ ref('stg_ons_prc') }}
    where table_id = 'P1'
) p
