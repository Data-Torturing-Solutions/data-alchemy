{# path of a silver Parquet table written by albedo / citrinitas #}
{% macro silver(name) -%}
  '{{ env_var("ALCHEMY_ROOT", "..") }}/data/silver/{{ name }}.parquet'
{%- endmacro %}
