-- Read-only database role for Metabase (manual alternative to `python -m blackbox db grant-reader`).
-- Run ONCE as a superuser connected to the project database (pgAdmin Query Tool, or psql -U postgres -d blackbox).
-- 1) Replace the three placeholders:  <reader_password>  <database_name>  <owner_role>  (owner_role = POSTGRES_USER, the role that runs dbt).
-- 2) Run the schemas AFTER `python -m blackbox db init` and `dbt build` so they exist; re-running is safe.
-- The role can read the analytical schemas only: NO access to `raw` (free-text review comments) and NO write privileges.
CREATE ROLE metabase_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '<reader_password>';
GRANT CONNECT ON DATABASE <database_name> TO metabase_reader;

GRANT USAGE ON SCHEMA staging, intermediate, marts, simulation TO metabase_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA staging, intermediate, marts, simulation TO metabase_reader;
-- Tables that dbt (or `blackbox sim generate`) creates LATER stay readable: default privileges are per creating role.
ALTER DEFAULT PRIVILEGES FOR ROLE <owner_role> IN SCHEMA staging, intermediate, marts, simulation GRANT SELECT ON TABLES TO metabase_reader;

REVOKE ALL ON SCHEMA raw FROM metabase_reader;
REVOKE ALL ON ALL TABLES IN SCHEMA raw FROM metabase_reader;
