$ErrorActionPreference = "Stop"
$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")

function Get-ToolStatus {
    param(
        [string] $Name,
        [string[]] $Command,
        [bool] $RequiredNow = $true,
        [string] $FallbackExecutable = ""
    )

    $executable = Get-Command $Command[0] -ErrorAction SilentlyContinue
    $commandToRun = $Command[0]
    $usedFallback = $false
    if (-not $executable) {
        if ($FallbackExecutable -and (Test-Path $FallbackExecutable)) {
            $commandToRun = $FallbackExecutable
            $usedFallback = $true
        }
        else {
            return [pscustomobject]@{
                Tool = $Name
                Status = if ($RequiredNow) { "missing" } else { "missing-deferred" }
                Detail = "$($Command[0]) not found on PATH"
            }
        }
    }

    try {
        if ($Name -eq "gradle") {
            $gradleHome = Join-Path $repoRoot ".gradle"
            $tmpDir = Join-Path $repoRoot ".tmp"
            New-Item -ItemType Directory -Force -Path $gradleHome, $tmpDir | Out-Null
            $env:GRADLE_USER_HOME = $gradleHome
            $env:GRADLE_OPTS = "-Djava.io.tmpdir=$tmpDir"
        }
        $oldErrorActionPreference = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $output = & $commandToRun @($Command[1..($Command.Count - 1)]) 2>&1
        $exitCode = $LASTEXITCODE
        $ErrorActionPreference = $oldErrorActionPreference
        $lines = @($output | ForEach-Object { $_.ToString() } | Where-Object { $_.Trim().Length -gt 0 })
        if ($exitCode -ne 0) {
            return [pscustomobject]@{
                Tool = $Name
                Status = "error"
                Detail = (($lines | Select-Object -First 2) -join " ")
            }
        }
        if ($Name -eq "gradle" -and $usedFallback) {
            $gradleHome = Split-Path (Split-Path $FallbackExecutable -Parent) -Parent
            $version = Split-Path $gradleHome -Leaf
            $lines = @("$version (local $gradleHome)")
        }
        elseif ($lines.Count -gt 2) {
            $lines = $lines | Select-Object -First 2
        }
        return [pscustomobject]@{
            Tool = $Name
            Status = "ok"
            Detail = ($lines -join " ")
        }
    }
    catch {
        return [pscustomobject]@{
            Tool = $Name
            Status = "error"
            Detail = $_.Exception.Message
        }
    }
}

$localGradle = "C:\THESIS\tools\gradle-9.5.0\bin\gradle.bat"
$results = @(
    Get-ToolStatus "git" @("git", "--version") $true
    Get-ToolStatus "python" @("python", "--version") $true
    Get-ToolStatus "java" @("java", "-version") $true
    Get-ToolStatus "vivado" @("vivado", "-version") $false
    Get-ToolStatus "gradle" @("gradle", "--version") $false $localGradle
    Get-ToolStatus "mvn" @("mvn", "--version") $false
)

$results | Format-Table -AutoSize

$requiredMissing = $results | Where-Object { $_.Status -in @("missing", "error") }
if ($requiredMissing) {
    exit 1
}

exit 0
