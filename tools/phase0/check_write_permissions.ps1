$ErrorActionPreference = "Stop"

$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$writableDirs = @(
    "artifacts\env",
    "artifacts\logs",
    "artifacts\runs",
    "artifacts\equivalence",
    "artifacts\qualification",
    "benchmarks\public"
)

foreach ($dir in $writableDirs) {
    $full = Join-Path $root $dir
    if (-not (Test-Path $full)) {
        Write-Error "Writable directory is missing: $dir"
        exit 1
    }

    $probe = Join-Path $full ".write_probe"
    try {
        "ok" | Set-Content -LiteralPath $probe -NoNewline
        Remove-Item -LiteralPath $probe -Force
    }
    catch {
        Write-Error "Directory is not writable: $dir ($($_.Exception.Message))"
        exit 1
    }
}

Write-Host "Writable directories ok."
exit 0
