select
    fhrsid::varchar as fhrsid,
    business_name,
    business_type,
    address,
    postcode,
    postcode_valid,
    postcode_district,
    rating_value_raw,
    rating_numeric,
    rating_status,
    rating_date,
    local_authority_name,
    latitude,
    longitude,
    name_norm,
    legal_form
from {{ source('silver', 'fsa_establishments') }}
