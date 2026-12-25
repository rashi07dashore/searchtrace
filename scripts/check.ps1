# Runs every automated check. Independent checks run in parallel.
# Usage: .\scripts\check.ps1 [-Live] [-Postgres] [-E2E]
#   -Postgres needs SEARCHTRACE_TEST_POSTGRES_URL. It must be an empty test database: it is wiped.
param([switch]$Live, [switch]$Postgres, [switch]$E2E)

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$bundledNode = Join-Path $env:LOCALAPPDATA 'searchtrace\node'
if (Test-Path $bundledNode) { $env:Path = "$bundledNode;$env:Path" }

$checks = [ordered]@{
    'ruff format' = 'uv run --no-sync ruff format --check .'
    'ruff lint'   = 'uv run --no-sync ruff check .'
    'mypy'        = 'uv run --no-sync mypy'
    'lockfile'    = 'uv lock --check'
    'secrets'     = 'uv run --no-sync python scripts/check_secrets.py'
}
if (Test-Path tests\unit\test_*.py) { $checks['unit tests'] = 'uv run --no-sync pytest -q tests/unit' }
if (Test-Path tests\integration\test_*.py) {
    $checks['integration tests'] = 'uv run --no-sync pytest -q tests/integration'
}
if (Test-Path tests\e2e\test_*.py) { $checks['demo test'] = 'uv run --no-sync pytest -q tests/e2e' }
if (Test-Path apps\dashboard\package.json) {
    $checks['dashboard lint'] = 'npm --prefix apps/dashboard run lint'
    $checks['dashboard types'] = 'npm --prefix apps/dashboard run typecheck'
    $checks['dashboard tests'] = 'npm --prefix apps/dashboard run test'
}
if ($Live) { $checks['live tests'] = 'uv run --no-sync pytest -q -m live tests/integration' }
if ($Postgres) { $checks['PostgreSQL tests'] = 'uv run --no-sync pytest -q -m postgres tests/integration' }

$jobs = foreach ($name in $checks.Keys) {
    Start-Job -Name $name -ArgumentList $root, $checks[$name] -ScriptBlock {
        param($dir, $command)
        Set-Location $dir
        $output = cmd /c "$command 2>&1"
        [pscustomobject]@{ Code = $LASTEXITCODE; Output = ($output -join "`n") }
    }
}
$failed = @()
foreach ($job in $jobs) {
    $result = $job | Wait-Job | Receive-Job
    Remove-Job $job
    $last = ($result.Output -split "`n" | Where-Object { $_.Trim() } | Select-Object -Last 1)
    if ($result.Code -eq 0) { Write-Host ("PASS  {0,-18} {1}" -f $job.Name, $last) }
    else { $failed += $job.Name; Write-Host "FAIL  $($job.Name)`n$($result.Output)" }
}

# These share files or ports with the checks above, so they run afterwards.
$after = [ordered]@{}
if (Test-Path apps\dashboard\package.json) { $after['dashboard build'] = 'npm --prefix apps/dashboard run build' }
if ($E2E) { $after['end-to-end tests'] = 'npm --prefix apps/dashboard run e2e' }
foreach ($name in $after.Keys) {
    $output = cmd /c "$($after[$name]) 2>&1"
    if ($LASTEXITCODE -eq 0) { Write-Host "PASS  $name" }
    else { $failed += $name; Write-Host "FAIL  $name`n$($output -join "`n")" }
}

if ($failed) { Write-Host "`nFailed: $($failed -join ', ')"; exit 1 }
Write-Host "`nAll checks passed."
