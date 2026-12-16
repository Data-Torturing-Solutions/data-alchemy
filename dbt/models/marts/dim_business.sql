-- One row per FSA food establishment, with the Companies House company it was linked to
-- (Citrinitas; no shared identifier exists between the two registers).
select
    l.fhrsid,
    l.business_name,
    l.business_type,
    l.address,
    l.postcode,
    l.local_authority_name,
    l.rating_numeric,
    l.rating_status,
    l.rating_date,
    l.company_number,
    c.company_name,
    c.company_status,
    c.company_category,
    c.incorporation_date,
    c.sic_texts[1] as primary_sic,
    c.postcode as registered_office_postcode,
    l.match_probability,
    l.match_reason,
    l.cluster_id,
    (l.company_number is not null) as is_linked
from {{ ref('int_fsa_company_links') }} l
left join {{ ref('stg_ch_companies') }} c using (company_number)
