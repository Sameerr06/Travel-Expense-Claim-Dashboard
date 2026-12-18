# Runs the same checks as .github/workflows/regression-tests.yml, plus the
# accessibility/security and reliability suites. Stops at the first failure and
# exits with a non-zero code.
#
#   .\tests\run-tests.ps1                 # everything
#   .\tests\run-tests.ps1 -SkipBrowser    # without the browser tests
#
# Tests this repository unless $env:TRAVEL_APP_ROOT points at another checkout.

param([switch]$SkipBrowser)

$ErrorActionPreference = "Stop"
$tests = $PSScriptRoot
$root = if ($env:TRAVEL_APP_ROOT) { $env:TRAVEL_APP_ROOT } else { Split-Path -Parent $tests }
$backend = Join-Path $root "backend"

$regression = Join-Path $tests "regression"
$a11y = Join-Path $tests "accessibility_security"
$reliability = Join-Path $tests "reliability"
$release = Join-Path $tests "release"

$steps = @(
    @{ Name = "Lint (ruff): regression tests and backend"; Dir = $regression; Args = @("-m", "ruff", "check", ".", $backend) },
    @{ Name = "Lint (ruff): other test folders"; Dir = $tests; Args = @("-m", "ruff", "check", $a11y, $reliability, $release) },
    @{ Name = "Unit tests"; Dir = $regression; Args = @("-m", "pytest", "unit", "-q", "-p", "no:cacheprovider") },
    @{ Name = "API and database tests"; Dir = $regression; Args = @("-m", "pytest", "integration", "-q", "-p", "no:cacheprovider") }
)
if (-not $SkipBrowser) {
    $steps += @{ Name = "Browser journey"; Dir = $regression; Args = @("-m", "pytest", "browser", "-q", "-p", "no:cacheprovider") }
}
$steps += @{ Name = "Live Supabase suite (skips unless configured)"; Dir = $regression; Args = @("-m", "pytest", "live", "-q", "-rs", "-p", "no:cacheprovider") }
if ($SkipBrowser) {
    $steps += @{ Name = "Accessibility and security (security only)"; Dir = $a11y; Args = @("-m", "pytest", "test_security_regression.py", "-q", "-p", "no:cacheprovider") }
} else {
    $steps += @{ Name = "Accessibility and security"; Dir = $a11y; Args = @("-m", "pytest", "-q", "-p", "no:cacheprovider") }
}
$steps += @{ Name = "Reliability and logging"; Dir = $reliability; Args = @("-m", "pytest", "-q", "-p", "no:cacheprovider") }

foreach ($step in $steps) {
    Write-Host "`n=== $($step.Name) ===" -ForegroundColor Cyan
    Push-Location -LiteralPath $step.Dir
    try { & python @($step.Args) } finally { Pop-Location }
    # pytest exit code 5 means "no tests collected" (the live suite skipping itself).
    if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne 5) {
        Write-Host "FAILED: $($step.Name) (exit $LASTEXITCODE)" -ForegroundColor Red
        exit $LASTEXITCODE
    }
}
Write-Host "`nAll checks passed." -ForegroundColor Green
exit 0
