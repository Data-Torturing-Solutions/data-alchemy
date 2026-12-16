select cluster_id, source, record_id, cluster_size
from {{ source('silver', 'entity_clusters') }}
