{# custom generic test: normalised postcodes look like "DT11 7ED" (outward, one space, inward) #}
{% test valid_uk_postcode(model, column_name) %}
select {{ column_name }} as bad_postcode
from {{ model }}
where {{ column_name }} is not null
  and not regexp_full_match({{ column_name }}, '[A-Z]{1,2}[0-9][A-Z0-9]? [0-9][ABD-HJLNP-UW-Z]{2}')
{% endtest %}
