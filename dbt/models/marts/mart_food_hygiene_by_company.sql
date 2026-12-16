-- Food hygiene ratings rolled up to the legal entity behind the shop sign.
select
    company_number,
    any_value(company_name) as company_name,
    any_value(company_status) as company_status,
    count(*) as establishments,
    count(rating_numeric) as rated_establishments,
    round(avg(rating_numeric), 2) as mean_rating,
    min(rating_numeric) as worst_rating,
    max(rating_numeric) as best_rating,
    count(*) filter (where rating_numeric <= 2) as establishments_rated_0_to_2,
    max(rating_date) as latest_rating_date,
    list(distinct business_name order by business_name) as trading_names,
    min(match_probability) as weakest_link_probability
from {{ ref('dim_business') }}
where is_linked
group by company_number
order by establishments desc, company_number
