-- Citrinitas links each FSA establishment to at most one company.
select left_id, count(*) as n
from {{ ref('stg_entity_links') }}
where left_source = 'fsa'
group by 1
having count(*) > 1
