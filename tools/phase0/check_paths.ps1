$ErrorActionPreference = "Stop"

$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$requiredPaths = @(
    "AGENTS.md",
    "docs\codex",
    "docs\api_refs",
    "docs\sources",
    "benchmarks\public\manifest.yaml",
    "benchmarks\public\fpl26_contest_benchmarks",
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

if ($missing.Count -gt 0) {
    Write-Error ("Missing required Phase 0 paths: " + ($missing -join ", "))
    exit 1
}

$dcpCount = (Get-ChildItem (Join-Path $root "benchmarks\public\fpl26_contest_benchmarks") -Filter "*.dcp" -File).Count
if ($dcpCount -ne 12) {
    Write-Error "Expected 12 public benchmark DCPs, found $dcpCount."
    exit 1
}

Write-Host "Phase 0 paths ok. Public benchmark DCP count: $dcpCount."
exit 0
