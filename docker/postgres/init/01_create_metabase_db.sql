-- Runs once, on first initialisation of the PostgreSQL data volume.
-- Metabase stores its own application metadata here, separate from the analytics warehouse.
CREATE DATABASE metabase;
