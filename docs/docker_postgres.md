# Docker and PostgreSQL setup

> The Compose file has been **parsed and structurally tested but never started** in the build environment (no Docker was available there). The database logic itself was tested against a real PostgreSQL 16.

## Option A: Docker Compose (recommended)
1. Install Docker Desktop (WSL2 backend on Windows) and start it.
2. `Copy-Item .env.example .env` and set `POSTGRES_PASSWORD` (and `METABASE_READER_PASSWORD` for later).
3. Start only the warehouse:
   ```powershell
   docker compose up -d postgres
   docker compose ps            # wait until the postgres service is "healthy"
   python -m blackbox db check  # "Connected to ..."
   ```
4. The first start also runs `docker/postgres/init/01_create_metabase_db.sql`, creating a separate `metabase` database for Metabase's own metadata. **Init scripts run only when the data volume is first created.**

Port clash (something already on 5432): set `POSTGRES_PORT=5433` in `.env` *before* the first `docker compose up`, and connect to 5433.

## Option B: your own PostgreSQL (14+; 16 was used)
Create a database and a user matching `.env` (in pgAdmin's Query Tool or `psql -U postgres`):
```sql
CREATE ROLE blackbox LOGIN PASSWORD 'your-own-password';
CREATE DATABASE blackbox OWNER blackbox;
```
Metabase is easiest with Docker; with a local PostgreSQL you can still run Metabase in Docker and point it at the host (`host.docker.internal`).

## Read-only role for Metabase
Metabase should never connect as the owner. After `db init` and a `dbt build`:
```powershell
python -m blackbox db grant-reader     # needs METABASE_READER_PASSWORD; creates role metabase_reader
```
It can read `staging`, `intermediate`, `marts`, `simulation`; it **cannot** read `raw` (free-text reviews) and cannot write. If your user may not create roles (typical for a local install), the command explains why and
`sql/ddl/02_metabase_reader.sql` contains the same statements to run once as a superuser. Verified in the build environment: reads work, `raw` and writes are denied, tables created later by dbt remain readable.

## Reset (destroys data)
```powershell
docker compose down -v      # deletes the Postgres volume, including loaded data and Metabase's metadata
```
Needed when you change `POSTGRES_PASSWORD` after the first start (the volume keeps the first password).

## Useful checks
```powershell
docker compose logs postgres --tail 50
docker compose exec postgres psql -U $env:POSTGRES_USER -d $env:POSTGRES_DB -c "\dn"     # lists the five schemas
```
