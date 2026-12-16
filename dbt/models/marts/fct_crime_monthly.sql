-- One row per month x police.uk category.
select
    month,
    police_category,
    police_category_label,
    comparison_group,
    in_ons_total,
    in_ons_period,
    count(*) as crimes,
    count(*) filter (where has_location) as crimes_with_location,
    count(*) filter (where not has_location) as crimes_without_location,
    count(*) filter (where persistent_id_rows > 1) as rows_sharing_persistent_id
from {{ ref('int_police_crimes_aligned') }}
group by all
order by month, police_category
