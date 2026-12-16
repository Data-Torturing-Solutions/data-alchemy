-- Where Dorset companies say they are: one row per registered-office postcode.
-- A few formation agents' and accountants' offices hold thousands of companies (the head of the distribution);
-- most postcodes hold one or two (the long tail). The busy offices are also written in many different ways,
-- so `line1_spellings` counts the distinct first address lines (upper-cased, trimmed) at each postcode.
with companies as (
    select
        postcode,
        postcode_district,
        company_status,
        upper(trim(address_line1)) as line1
    from {{ ref('stg_ch_companies') }}
    where postcode_valid
),

offices as (
    select
        postcode,
        any_value(postcode_district) as postcode_district,
        count(*) as companies,
        count(*) filter (where company_status = 'Active') as active_companies,
        count(distinct line1) as line1_spellings,
        mode(line1) as most_common_line1
    from companies
    group by postcode
)

select
    *,
    row_number() over (order by companies desc, postcode) as office_rank,
    sum(companies) over (order by companies desc, postcode rows between unbounded preceding and current row)
        / sum(companies) over () as cumulative_share
from offices
order by office_rank
