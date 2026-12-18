# Connecting pgAdmin to the BlackBox database

pgAdmin is optional; everything also works through the `blackbox` CLI or `psql`.

## 1. Make sure PostgreSQL is running
```bash
docker compose up -d postgres      # or start your own local PostgreSQL
python -m blackbox db check        # should print "Connected to ..."
```

## 2. Register the server in pgAdmin
1. Right-click **Servers** -> **Register** -> **Server...**
2. **General** tab - Name: `BlackBox (local)`.
3. **Connection** tab, using the values from your `.env`:
   | Field | Value |
   |---|---|
   | Host name/address | `localhost` (`POSTGRES_HOST`) |
   | Port | `5432` or your `POSTGRES_PORT` |
   | Maintenance database | `blackbox` (`POSTGRES_DB`) |
   | Username | `blackbox` (`POSTGRES_USER`) |
   | Password | your `POSTGRES_PASSWORD` (tick *Save password* only on a personal machine) |
4. **Save**.

If pgAdmin itself runs inside Docker and PostgreSQL runs on the host, use host `host.docker.internal`.

## 3. Browse the data
`Servers > BlackBox (local) > Databases > blackbox > Schemas` - expect `raw`, `staging`, `intermediate`, `marts`,
`simulation`. Open `raw > Tables`, right-click a table -> **View/Edit Data -> First 100 Rows**.
Use **Tools -> Query Tool** to run SQL.

## Troubleshooting
- *Connection refused:* the container is not running or the port differs - `docker compose ps`.
- *Password authentication failed:* the Docker volume keeps the password it was first created with.
- *Two PostgreSQL servers:* only one can own a port. Set `POSTGRES_PORT=5433` in `.env`, restart the container,
  and connect pgAdmin to 5433.
- Never paste your real password into issues, screenshots or chat.
