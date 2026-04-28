$ErrorActionPreference = "Stop"

$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$requiredPaths = @(
    "AGENTS.md",
    "docs\codex",
    "docs\api_refs",
    "docs\sources",
    "artifacts\env",
    "artifacts\logs",
    "artifacts\runs",
    "artifacts\equivalence",
    "artifacts\qualification"
)

$missing = @()
foreach ($path in $requiredPaths) {
    $candidate = Join-Path $root $path
    if (-not (Test-Path $candidate)) {
        $missing += $path
    }
}

$benchmarkRoot = "C:\THESIS\fpl26-benchmarks"
$benchmarkPaths = @(
    "$benchmarkRoot\Input\fpl26_contest_benchmarks",
    "$benchmarkRoot\Input\archives",
    "$benchmarkRoot\Output",
    "$benchmarkRoot\Scratch"
)

foreach ($path in $benchmarkPaths) {
    if (-not (Test-Path $path)) {
        $missing += $path
    }
}

if ($missing.Count -gt 0) {
    Write-Error ("Missing required Phase 0 paths: " + ($missing -join ", "))
    exit 1
}

$dcpCount = (Get-ChildItem "$benchmarkRoot\Input\fpl26_contest_benchmarks" -Filter "*.dcp" -File).Count
if ($dcpCount -ne 12) {
    Write-Error "Expected 12 public benchmark DCPs, found $dcpCount."
    exit 1
}

$repoLocalDcpCount = (Get-ChildItem (Join-Path $root "benchmarks\public") -Filter "*.dcp" -File -Recurse -ErrorAction SilentlyContinue).Count
if ($repoLocalDcpCount -ne 0) {
    Write-Error "Benchmark DCPs must not live inside the repo. Found $repoLocalDcpCount under benchmarks\public."
    exit 1
}

$writableInputDcpCount = (Get-ChildItem "$benchmarkRoot\Input\fpl26_contest_benchmarks" -Filter "*.dcp" -File | Where-Object { -not $_.IsReadOnly }).Count
if ($writableInputDcpCount -ne 0) {
    Write-Error "Benchmark input DCPs should be read-only. Found $writableInputDcpCount writable DCPs."
    exit 1
}

Write-Host "Phase 0 paths ok. Public benchmark DCP count: $dcpCount."
exit 0
