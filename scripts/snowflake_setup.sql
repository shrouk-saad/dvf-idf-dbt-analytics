-- One-time Snowflake setup for this project (run once as ACCOUNTADMIN).
-- Least privilege: a dedicated role owns the project database, and a small
-- warehouse suspends itself after 60 seconds so an idle account costs nothing.

create role if not exists dvf_transformer;

create warehouse if not exists dvf_wh
    warehouse_size = 'XSMALL'
    auto_suspend = 60
    auto_resume = true
    initially_suspended = true;

create database if not exists dvf_idf;
create schema if not exists dvf_idf.raw;        -- raw DVF lines, loaded as text
create schema if not exists dvf_idf.analytics;  -- dbt models

grant usage, operate on warehouse dvf_wh to role dvf_transformer;
grant ownership on database dvf_idf to role dvf_transformer copy current grants;
grant ownership on schema dvf_idf.raw to role dvf_transformer copy current grants;
grant ownership on schema dvf_idf.analytics to role dvf_transformer copy current grants;

-- Service user for dbt and the loader: key-pair authentication only, no password.
create user if not exists dvf_dbt
    type = service
    default_role = dvf_transformer
    default_warehouse = dvf_wh
    default_namespace = dvf_idf.analytics;
-- alter user dvf_dbt set rsa_public_key = '<public key, without the BEGIN/END lines>';
grant role dvf_transformer to user dvf_dbt;
