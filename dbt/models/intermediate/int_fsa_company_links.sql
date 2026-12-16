-- FSA establishments with their linked Companies House company (if any).
select
    f.*,
    l.right_id as company_number,
    l.match_probability,
    l.match_reason,
    c.cluster_id
from {{ ref('stg_fsa_establishments') }} f
left join {{ ref('stg_entity_links') }} l
       on l.left_source = 'fsa' and l.left_id = f.fhrsid and l.right_source = 'companies_house'
left join {{ ref('stg_entity_clusters') }} c
       on c.source = 'fsa' and c.record_id = f.fhrsid
