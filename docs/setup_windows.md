# Local setup on Windows (PowerShell)

> Written for Windows 10/11 with PowerShell. **Not tested on Windows** in the build environment; the commands are standard, but report any difference. On macOS/Linux use the same steps with `source .venv/bin/activate`, `cp`, and `scripts/validate-all.sh`.

## 1. Prerequisites
| Tool | Why | Check |
|---|---|---|
| Python 3.10 or newer (3.12 was used) | the `blackbox` CLI, dbt | `python --version` |
| Git (optional) | version control | `git --version` |
| Docker Desktop (WSL2 backend) *or* a local PostgreSQL 14+ | the warehouse; Metabase | `docker --version` |
| pgAdmin (optional) | database GUI | see `docs/pgadmin.md` |

## 2. Get the project and create the environment
```powershell
# in the folder where you extracted the project
cd project-blackbox
python -m venv .venv
.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope Process RemoteSigned   (affects only this window)
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
pip install -e .
python -m blackbox --version         # expect: blackbox 0.3.0
```
`requirements.txt` pins **dbt-core 1.12.7** and **dbt-postgres 1.11.0** (stable releases; an unpinned install once resolved to a pre-release).

## 3. Configuration
```powershell
Copy-Item .env.example .env
notepad .env                         # choose YOUR OWN passwords; never commit .env
python -m blackbox config            # shows what the tools will use (passwords masked)
. .\scripts\load-env.ps1             # loads .env into this PowerShell session (needed by dbt); note the leading dot
```
Re-run the `load-env` line in every new PowerShell window before using `dbt`.

## 4. Run the tests that need no database
```powershell
python -m pytest -q                  # integration tests are skipped automatically
```

## 5. Database
Follow `docs/docker_postgres.md` (Docker) or use your own PostgreSQL, then:
```powershell
python -m blackbox db check
python -m blackbox db init
```

## 6. Data (manual, once)
Download the Olist dataset from Kaggle (<https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce>), extract the **nine CSV files directly into `data\raw\olist\`**, then:
```powershell
python -m blackbox inventory
```

## 7. The whole pipeline in one go (recommended for the final validation)
```powershell
.\scripts\validate-all.ps1           # add -Reload if the raw tables are already loaded
```
or step by step: see `docs/final_validation_checklist.md`.

## 8. Where things are written
`reports\` (git-ignored): `verification\`, `investigations\`, `analysis\`, `simulation\`, `ingestion\`. `dbt\target\` and `dbt\logs\` are also git-ignored.

## 9. Common PowerShell pitfalls
| Symptom | Fix |
|---|---|
| `running scripts is disabled on this system` | `Set-ExecutionPolicy -Scope Process RemoteSigned` in that window |
| `dbt: The term 'dbt' is not recognized` | activate the venv (`.venv\Scripts\Activate.ps1`) |
| dbt: `Env var required but not provided: 'POSTGRES_PASSWORD'` | run `. .\scripts\load-env.ps1` first |
| Backslashes in paths | `BLACKBOX_DATA_DIR` accepts `/` or `\`; relative paths resolve against the project root |
| More in | `docs/troubleshooting.md` |
