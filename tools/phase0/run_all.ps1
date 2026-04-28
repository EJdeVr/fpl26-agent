$ErrorActionPreference = "Stop"

$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $root

$checks = @(
    "check_versions.ps1",
    "check_paths.ps1",
    "check_repo_layout.ps1",
    "check_write_permissions.ps1"
)

$failed = $false
foreach ($check in $checks) {
    Write-Host "== $check =="
    & (Join-Path $PSScriptRoot $check)
    if ($LASTEXITCODE -ne 0) {
        $failed = $true
    }
}

if ($failed) {
    exit 1
}

exit 0
