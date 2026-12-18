{#
  The project runs unchanged on DuckDB (local and CI) and on Snowflake.
  Almost all SQL is portable as written (count(case when ...), max_by, median,
  group by all, select * exclude); this macro covers the one construct that is not.
#}

{# Hash of a whole row, used only to order identical lines deterministically. #}
{% macro row_hash(relation_alias) %}
    {{ return(adapter.dispatch('row_hash')(relation_alias)) }}
{% endmacro %}

{% macro default__row_hash(relation_alias) %}
    md5(cast({{ relation_alias }} as varchar))
{% endmacro %}

{% macro snowflake__row_hash(relation_alias) %}
    md5(to_varchar(object_construct_keep_null({{ relation_alias }}.*)))
{% endmacro %}
