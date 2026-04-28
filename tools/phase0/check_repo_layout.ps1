$ErrorActionPreference = "Stop"

$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $root

if (-not (Test-Path ".git")) {
    Write-Error "This directory is not initialized as a git repository."
    exit 1
}

$mustExist = @(
    ".gitignore",
    ".gitattributes",
    "AGENTS.md",
    "docs\codex\repo_map.md",
    "tools\phase0",
    "tools\phase0\gradle.ps1",
    "benchmarks\public\README.md",
    "benchmarks\public\manifest.yaml"
)

foreach ($path in $mustExist) {
    if (-not (Test-Path $path)) {
        Write-Error "Required repo file or directory is missing: $path"
        exit 1
    }
}

$runtimeDirs = @("src", "java", "tcl", "configs", "schemas", "tests")
$unexpectedRuntimeDirs = $runtimeDirs | Where-Object { Test-Path $_ }
if ($unexpectedRuntimeDirs) {
    Write-Warning ("Runtime directories already exist before implementation: " + ($unexpectedRuntimeDirs -join ", "))
}

Write-Host "Repo layout ok for Phase 0."
exit 0
