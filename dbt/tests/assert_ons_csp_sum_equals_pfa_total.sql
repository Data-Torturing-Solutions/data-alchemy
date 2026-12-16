-- The CSP rows of ONS Table C2 (incl. "Unassigned <force>") must add up to the force row.
-- If ONS ever publishes a table where they do not, we want to know before we compare with it.
with csp as (
  select pfa_code, offence_group, sum(value) as csp_sum
  from {{ ref('stg_ons_prc') }}
  where table_id = 'C2' and area_level = 'csp' and measure = 'count'
  group by all
), pfa as (
  select pfa_code, offence_group, value as pfa_value
  from {{ ref('stg_ons_prc') }}
  where table_id = 'C2' and area_level = 'pfa' and measure = 'count'
)
select pfa.*, csp.csp_sum
from pfa join csp using (pfa_code, offence_group)
where abs(pfa.pfa_value - csp.csp_sum) > 0.5
