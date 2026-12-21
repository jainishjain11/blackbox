# End-to-end validation sequence for Windows PowerShell. Stops at the first failing step.
# NOT TESTED ON WINDOWS in the build environment: it is a direct translation of scripts/validate-all.sh, which WAS run on Linux.
#   Prerequisites: PostgreSQL reachable, .env filled in, data in data\raw\olist\, venv active with dependencies installed.
#   Usage:  .\scripts\validate-all.ps1            (add -Reload to replace already-loaded raw tables)
param([switch]$Reload)
$ErrorActionPreference = "Stop"
$mode = if ($Reload) { "replace" } else { "fail" }
function Step([string]$title, [scriptblock]$cmd) {
    Write-Host "`n=== $title ===" -ForegroundColor Cyan
    & $cmd
    if ($LASTEXITCODE -ne 0) { throw "Step failed: $title (exit code $LASTEXITCODE)" }
}
. "$PSScriptRoot\load-env.ps1"
$env:DBT_PROFILES_DIR = "dbt"

Step "1. Unit tests (no database needed)"               { python -m pytest -q -p no:cacheprovider }
Step "2. Database connectivity"                           { python -m blackbox db check }
Step "3. Schemas and raw tables"                          { python -m blackbox db init }
Step "4. Source files present"                            { python -m blackbox inventory }
Step "5. Load raw data (mode=$mode)"                      { python -m blackbox ingest --mode $mode }
Step "6. Phase 1 quality checks"                          { python -m blackbox quality --fail-on fail }
Step "7. Verify schema assumptions against the data"      { python -m blackbox verify-data }
Step "8. dbt: staging -> intermediate -> marts (+ tests)" { dbt build --project-dir dbt --exclude tag:simulation }
Step "9. Independent Decimal reconciliation vs dbt"       { python -m blackbox verify-recon }
Step "10. SQL investigations (simulation ones skip)"      { python -m blackbox sql run }
Step "11. Statistical / peer-relative analysis"           { python -m blackbox analyze }
Step "12. SYNTHETIC ledger: evaluate + persist detections" { python -m blackbox sim evaluate --seeds 10 --sweep }
Step "13. dbt: simulation models and tests"               { dbt build --project-dir dbt --select tag:simulation }
Step "14. Read-only role for Metabase"                    { python -m blackbox db grant-reader }
Step "15. Dashboard assets: static + run every question"  { python -m blackbox dashboards validate --run-sql }
Step "16. Generated docs are up to date"                  { python -m blackbox docs generate --check; python -m blackbox dashboards inventory --check; python -m blackbox db export-ddl --check }
Write-Host "`nALL STEPS PASSED. Next: Metabase (docs\metabase_setup.md), then screenshots (docs\screenshot_checklist.md)." -ForegroundColor Green
