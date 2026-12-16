-- The assay compares police.uk with the ONS reference year: every month of that year must be landed.
with ons as (
  select min(period_start) as s, max(period_end) as e
  from {{ ref('stg_ons_prc') }} where table_id = 'P1'
), months as (
  select unnest(generate_series(s, e, interval 1 month))::date as month from ons
)
select months.month
from months
left join (select distinct month from {{ ref('stg_police_crimes') }}) p using (month)
where p.month is null
