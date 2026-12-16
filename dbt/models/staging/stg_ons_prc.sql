select
    table_id, area_level, pfa_code, pfa_name, area_code, area_name, area_key,
    csp_code, csp_name, la_code, la_name, measure, offence_group,
    period_start, period_end, value, marker, notes
from {{ source('silver', 'ons_prc') }}
