select left_source, left_id, right_source, right_id, match_probability, match_weight, match_reason
from {{ source('silver', 'entity_links') }}
