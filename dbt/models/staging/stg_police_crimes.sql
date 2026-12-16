select
    crime_id,
    persistent_id,
    month,
    category as police_category,
    has_location,
    latitude,
    longitude,
    street_name,
    location_type,
    outcome_category,
    outcome_month,
    neighbourhood,
    n_landed,
    coalesce(persistent_id_rows, 1) as persistent_id_rows
from {{ source('silver', 'police_crimes') }}
