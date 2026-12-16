select table_id, area_name, area_key, area_level, measure, year_label,
       period_start, period_end, value, marker, notes
from {{ source('silver', 'moj_table_4') }}
