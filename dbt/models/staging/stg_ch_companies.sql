select
    company_number,
    company_name,
    name_norm,
    legal_form,
    company_category,
    company_status,
    incorporation_date,
    address,
    postcode,
    postcode_district,
    county,
    sic_codes,
    sic_texts
from {{ source('silver', 'ch_companies') }}
